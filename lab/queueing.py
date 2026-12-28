"""Serverless data queue for a trusted, access-controlled shared directory.

Requires coherent directory reads, atomic no-replace hard links on the same
volume and synchronized worker clocks. Each job has an immutable input and
append-only, numbered state records. Publishing version N+1 is the only way
to transition from N. Results are part of the terminal record. Never delete
or edit records in a live queue. Do not use a cloud sync folder.

Only receipt publication is fenced. An expired or disconnected game process
might still be running. Confirm it has stopped before requeue or retry=True.
This module never interprets inputs as paths, commands or executable code.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat
import tempfile
import time
from typing import Callable, Iterable, Mapping


TEMPLATES = frozenset({"steady", "market", "labor", "construction", "reinforcement", "joint",
                        "contingency", "smoke", "orders", "sensors", "panel", "decade", "campaign"})
_ID = re.compile(r"[a-f0-9]{64}")
_NODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_INPUT, _RESULT, _RECORD = 64 * 1024, 512 * 1024, 640 * 1024
_SUFFIX = ".000000000000.json"


class QueueError(RuntimeError):
    """Unreadable or unsafe queue."""


class AtomicityError(QueueError):
    """The share could not commit a no-replace transition."""


class Conflict(QueueError):
    """An incompatible state already exists."""


class StaleLease(Conflict):
    """Expired, changed, superseded or otherwise invalid ticket."""


@dataclass(frozen=True)
class Lease:
    job_id: str
    template: str
    params: dict
    node: str
    token: str = field(repr=False)
    expires_at: float
    attempt: int


def _encode(data: dict, limit: int) -> bytes:
    if type(data) is not dict:
        raise ValueError("JSON object required")
    remaining = 40_000 if limit == _RECORD else 32_000
    chars = limit

    def check(v, depth):
        nonlocal remaining, chars
        remaining -= 1
        if remaining < 0 or depth > (16 if limit == _RECORD else 12):
            raise ValueError("JSON too complex")
        if type(v) is dict:
            if len(v) > remaining:
                raise ValueError("too many JSON keys")
            for k, value in v.items():
                if type(k) is not str or len(k) > 256:
                    raise ValueError("invalid JSON key")
                chars -= len(k)
                check(value, depth + 1)
        elif type(v) is list:
            if len(v) > remaining:
                raise ValueError("JSON array too large")
            for item in v:
                check(item, depth + 1)
        elif type(v) is str:
            chars -= len(v)
        elif type(v) is int:
            if v.bit_length() > 256:
                raise ValueError("JSON integer too large")
        elif type(v) is float:
            if not math.isfinite(v):
                raise ValueError("non-finite JSON number")
        elif v is not None and type(v) is not bool:
            raise ValueError("invalid JSON value")
        if chars < 0:
            raise ValueError("JSON too large")

    check(data, 0)
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False,
                     separators=(",", ":")).encode("utf-8")
    if len(raw) > limit:
        raise ValueError("JSON too large")
    return raw


def _finite(value):
    if (type(value) not in (int, float) or type(value) is int and value.bit_length() > 1023
            or not math.isfinite(value)):
        raise ValueError("finite time required")
    return float(value)


def _node(name):
    if (type(name) is not str or not _NODE.fullmatch(name)
            or name.lower() in {"anon", "anonymous", "unknown", "none", "null"}):
        raise ValueError("a named worker is required")
    return name


def _job(key):
    if type(key) is not str or not _ID.fullmatch(key):
        raise ValueError("invalid job id")
    return key


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _link_like(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0)
                                             & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _regular(path):
    info = path.lstat()
    if _link_like(info) or not stat.S_ISREG(info.st_mode) or info.st_size > _RECORD:
        raise QueueError("unsafe or oversized queue record")
    return info


def _read(path):
    info = _regular(path)
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0)
                 | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as f:
        if not os.path.samestat(info, os.fstat(f.fileno())):
            raise QueueError("queue record changed during read")
        raw = f.read(_RECORD + 1)
    try:
        data = json.loads(raw.decode("utf-8"))
        if _encode(data, _RECORD) != raw:
            raise ValueError("non-canonical record")
    except (ValueError, RecursionError) as exc:
        raise QueueError("corrupt queue record") from exc
    return data


class Queue:
    def __init__(self, root, templates: Mapping[str, Callable[[dict], None]], *,
                 lease_seconds: float = 900, clock: Callable[[], float] = time.time):
        self._templates = dict(templates)
        if (not self._templates or not self._templates.keys() <= TEMPLATES
                or not all(callable(check) for check in self._templates.values())):
            raise ValueError("register known templates and validators")
        self.lease_seconds = _finite(lease_seconds)
        if self.lease_seconds <= 0 or not callable(clock):
            raise ValueError("positive lease duration and callable clock required")
        self._clock = clock
        self.root = Path(os.path.abspath(root))
        self._check_root(create=True)

    def _check_root(self, create=False):
        for directory in (*reversed(self.root.parents), self.root):
            try:
                info = directory.lstat()
            except FileNotFoundError:
                if not create:
                    raise QueueError("queue directory missing")
                directory.mkdir(mode=0o700, exist_ok=True)
                info = directory.lstat()
            if _link_like(info) or not stat.S_ISDIR(info.st_mode):
                raise QueueError("queue path may not traverse links or non-directories")

    def _now(self):
        return _finite(self._clock())

    def _publish(self, job, seq, data, *, before=None):
        raw = _encode(data, _RECORD)
        target = self.root / f"{_job(job)}.{seq:012d}.json"
        self._check_root()
        fd, tmp = tempfile.mkstemp(prefix=".writing-", dir=self.root)
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(raw)
                out.flush()
                os.fsync(out.fileno())
            if before is not None and self._now() >= before:
                raise StaleLease("lease expired before publication")
            try:
                os.link(tmp, target)
            except FileExistsError:
                return False
            except OSError as exc:
                raise AtomicityError("queue requires atomic same-volume hard links") from exc
            return True
        finally:
            # An interrupted writer may leave a .writing- file. It can never
            # become visible as a job, and readers never delete other writers' files.
            try:
                os.unlink(tmp)
            except OSError:
                pass

    def _ids(self):
        self._check_root()
        with os.scandir(self.root) as entries:
            return sorted(e.name[:64] for e in entries if e.name[64:] == _SUFFIX
                          and _ID.fullmatch(e.name[:64]))

    def _input(self, job):
        try:
            data = _read(self.root / (_job(job) + _SUFFIX))
        except FileNotFoundError as exc:
            raise KeyError(job) from exc
        if (_digest(_encode(data, _RECORD)) != job or set(data) != {"template", "params"}
                or type(data["template"]) is not str or data["template"] not in TEMPLATES):
            raise QueueError("input does not match job identity")
        _encode(data["params"], _INPUT)
        return data

    def _head(self, job):
        # Find the last immutable record by exponential and binary probing.
        # A competing transition after the read can win only by filling the
        # exact slot that _publish will attempt. No unconditional overwrite.
        def exists(i):
            try:
                _regular(self.root / f"{job}.{i:012d}.json")
                return True
            except FileNotFoundError:
                return False

        lo, hi = 0, 1
        while exists(hi):
            lo, hi = hi, 2 * hi
        while hi > lo + 1:
            mid = (hi + lo) // 2
            if exists(mid):
                lo = mid
            else:
                hi = mid
        if not lo:
            return 0, dict(state="pending", attempt=0, node=None, expires_at=None, reason="")
        state = _read(self.root / f"{job}.{lo:012d}.json")
        if (state.get("job_id") != job or state.get("sequence") != lo
                or state.get("state") not in ("pending", "leased", "held", "completed")
                or type(state.get("attempt")) is not int or state["attempt"] < 1
                or not {"node", "expires_at", "reason"} <= state.keys()
                or (state["state"] == "completed") != ("result" in state)):
            raise QueueError("invalid state record")
        return lo, state

    def _change(self, job, seq, state, *, before=None):
        return self._publish(job, seq + 1, dict(state, job_id=job, sequence=seq + 1),
                             before=before)

    def submit(self, template: str, params: dict) -> str:
        if type(template) is not str or template not in self._templates:
            raise ValueError("template not registered")
        frozen = _encode(params, _INPUT)
        self._templates[template](json.loads(frozen))
        data = dict(template=template, params=json.loads(frozen))
        job = _digest(_encode(data, _RECORD))
        if not self._publish(job, 0, data):
            self._input(job)
        return job

    def _issue(self, job, seq, inputs, node, attempt, before=None):
        now = self._now()
        expires = _finite(now + self.lease_seconds)
        if expires <= now:
            raise ValueError("lease duration below clock resolution")
        token = secrets.token_hex(32)
        state = dict(state="leased", node=node, attempt=attempt, reason="",
                     expires_at=expires, receipt=_digest(token.encode()))
        if self._change(job, seq, state, before=min(before, expires) if before is not None else expires):
            return Lease(job, inputs["template"], inputs["params"], node, token, expires, attempt)
        return None

    def claim(self, node: str, *, templates: Iterable[str] | None = None) -> Lease | None:
        node = _node(node)
        supported = set(self._templates) if templates is None else set(templates)
        if not supported <= self._templates.keys():
            raise ValueError("unregistered template requested")
        for job in self._ids():
            seq, state = self._head(job)
            if state["state"] != "pending":
                continue
            data = self._input(job)
            if data["template"] not in supported:
                continue
            self._templates[data["template"]](json.loads(_encode(data["params"], _INPUT)))
            ticket = self._issue(job, seq, data, node, state["attempt"] + 1)
            if ticket:
                return ticket
        return None

    def _owned(self, ticket, receipt=False):
        if (not isinstance(ticket, Lease) or type(ticket.template) is not str
                or ticket.template not in self._templates or type(ticket.attempt) is not int):
            raise StaleLease("lease required")
        self._check_root()
        data = self._input(ticket.job_id)
        seq, state = self._head(ticket.job_id)
        if (state["state"] != "leased" and not (receipt and state["state"] == "completed")
                or ticket.node != state["node"] or ticket.attempt != state["attempt"]
                or ticket.expires_at != state["expires_at"] or ticket.template != data["template"]
                or type(ticket.token) is not str or not _ID.fullmatch(ticket.token)
                or not secrets.compare_digest(_digest(ticket.token.encode()), state.get("receipt", ""))
                or _encode(ticket.params, _INPUT) != _encode(data["params"], _INPUT)):
            raise StaleLease("not the current ticket")
        if state["state"] == "leased" and self._now() >= ticket.expires_at:
            raise StaleLease("lease expired")
        return seq, state, data

    def renew(self, lease: Lease) -> Lease:
        seq, _, data = self._owned(lease)
        new = self._issue(lease.job_id, seq, data, lease.node, lease.attempt, lease.expires_at)
        if not new:
            raise StaleLease("ticket changed during renewal")
        return new

    def complete(self, lease: Lease, result: dict) -> str:
        raw = _encode(result, _RESULT)
        for _ in range(2):
            seq, state, _ = self._owned(lease, receipt=True)
            if state["state"] == "completed":
                if _encode(state["result"], _RESULT) != raw:
                    raise Conflict("a different result was already accepted")
                return lease.job_id
            state.update(state="completed", result=json.loads(raw))
            if self._change(lease.job_id, seq, state, before=lease.expires_at):
                return lease.job_id
        raise StaleLease("ticket changed during completion")

    def _release(self, job, seq, state, retry, reason, before=None):
        if type(retry) is not bool or type(reason) is not str or len(reason) > 512:
            raise ValueError("explicit boolean retry and short reason required")
        next_state = dict(state="pending" if retry else "held", attempt=state["attempt"],
                          expires_at=None, node=None if retry else state["node"], reason=reason)
        return self._change(job, seq, next_state, before=before)

    def abandon(self, lease: Lease, *, retry: bool = False, reason: str = "") -> None:
        seq, state, _ = self._owned(lease)
        if not self._release(lease.job_id, seq, state, retry, reason, lease.expires_at):
            raise StaleLease("ticket changed during abandonment")

    def recover(self, *, retry: bool = False) -> list[str]:
        if type(retry) is not bool:
            raise ValueError("explicit boolean retry required")
        recovered = []
        for job in self._ids():
            seq, state = self._head(job)
            if (state["state"] == "leased" and self._now() >= state["expires_at"]
                    and self._input(job)["template"] in self._templates):
                if self._release(job, seq, state, retry, "lease expired"):
                    recovered.append(job)
        return recovered

    def requeue(self, job_id: str) -> None:
        self._check_root()
        if self._input(job_id)["template"] not in self._templates:
            raise Conflict("unregistered template")
        seq, state = self._head(job_id)
        if state["state"] != "held" or not self._release(job_id, seq, state, True, "explicit retry"):
            raise Conflict("only a held job may be requeued")

    def status(self, job_id: str) -> dict:
        self._check_root()
        data = self._input(job_id)
        _, state = self._head(job_id)
        fields = ("state", "attempt", "node", "expires_at", "reason")
        return dict(data, job_id=job_id, **{k: state[k] for k in fields})

    def result(self, job_id: str) -> dict | None:
        self._check_root()
        self._input(job_id)
        _, state = self._head(job_id)
        return state.get("result")
