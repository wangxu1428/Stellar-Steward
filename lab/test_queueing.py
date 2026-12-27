"""No game installation required. All participants use a fresh temporary share."""
from dataclasses import asdict, replace
import errno
import multiprocessing as mp
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lab.queueing import AtomicityError, Conflict, Lease, Queue, QueueError, StaleLease


def _validate(params):
    if set(params) != {"seed"} or type(params["seed"]) is not int:
        raise ValueError("expected one integer seed")


def _race(root, barrier, output, index):
    q = Queue(root, {"market": _validate})
    barrier.wait(timeout=30)
    job = q.submit("market", {"seed": 9})
    barrier.wait(timeout=30)
    lease = q.claim(f"worker{index}")
    output.put((job, lease))


class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="queue-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "jobs"
        self.now = 100
        self.q = Queue(self.root, {"market": _validate, "labor": _validate},
                       lease_seconds=10, clock=lambda: self.now)

    def test_simultaneous_processes(self):
        ctx = mp.get_context("spawn")
        n = 5
        barrier, results = ctx.Barrier(n), ctx.Queue()
        workers = [ctx.Process(target=_race, args=(self.root, barrier, results, i)) for i in range(n)]
        try:
            for worker in workers:
                worker.start()
            replies = [results.get(timeout=45) for _ in workers]
            for worker in workers:
                worker.join(15)
                self.assertEqual(worker.exitcode, 0)
        finally:
            for worker in workers:
                if worker.is_alive():
                    worker.terminate()
                    worker.join(10)
            results.close()
            results.join_thread()
        self.assertEqual(len({job for job, _ in replies}), 1)
        leases = [ticket for _, ticket in replies if ticket]
        self.assertEqual(len(leases), 1)
        self.assertEqual(leases[0].attempt, 1)
        self.assertIsNone(self.q.claim("other"))

    def test_support_and_dedup(self):
        job = self.q.submit("labor", {"seed": 1})
        other = Queue(self.root, {"market": _validate})
        self.assertIsNone(other.claim("secondary"))
        self.assertIsNone(self.q.claim("primary", templates=["market"]))
        self.assertIsNone(self.q.claim("primary", templates=[]))
        with self.assertRaises(ValueError):
            self.q.claim("primary", templates=["random"])
        extra = self.q.submit("market", {"seed": 1})
        self.assertNotEqual(job, extra)
        self.assertEqual(self.q.claim("primary", templates=["labor"]).job_id, job)
        self.assertEqual(other.claim("secondary").job_id, extra)
        self.assertEqual(other.submit("market", {"seed": 1}), extra)
        self.assertIsNone(other.claim("third"))

    def test_idempotent_result_and_renewal(self):
        job = self.q.submit("market", {"seed": 2})
        self.assertIsNone(self.q.result(job))
        first = self.q.claim("a")
        self.now += 7
        second = self.q.renew(first)
        self.assertEqual(second.expires_at, 117)
        self.assertNotEqual(second.token, first.token)
        self.assertNotIn("token", self.q.status(job))
        self.assertNotIn(second.token, repr(second))
        with self.assertRaises(StaleLease):
            self.q.complete(first, {"x": 0})
        for altered in (replace(second, node="b"), replace(second, params={"seed": 11}),
                        replace(second, token="a"*64), replace(second, attempt=9)):
            with self.assertRaises(StaleLease):
                self.q.complete(altered, {})
        ticket = Lease(**asdict(second))
        self.assertEqual(self.q.complete(ticket, {"x": 1, "y": 2}), job)
        self.now += 999
        self.assertEqual(self.q.complete(ticket, {"y": 2, "x": 1}), job)
        with self.assertRaises(Conflict):
            self.q.complete(ticket, {"x": True, "y": 2})
        self.assertEqual(self.q.status(job)["state"], "completed")
        self.assertEqual(self.q.result(job), {"x": 1, "y": 2})
        self.assertEqual(self.q.submit("market", {"seed": 2}), job)
        self.assertIsNone(self.q.claim("b"))
        self.assertFalse(self.q.recover(retry=True))
        with self.assertRaises(Conflict):
            self.q.requeue(job)

    def test_expiry_is_quarantined_until_released(self):
        job = self.q.submit("market", {"seed": 3})
        lease = self.q.claim("a")
        with self.assertRaises(Conflict):
            self.q.requeue(job)
        self.assertFalse(self.q.recover(retry=True))
        self.now = lease.expires_at
        self.assertIsNone(self.q.claim("b"))
        for operation in (self.q.renew, self.q.abandon, lambda t: self.q.complete(t, {"old": True})):
            with self.assertRaises(StaleLease):
                operation(lease)
        self.assertEqual(self.q.recover(), [job])
        self.assertEqual(self.q.status(job)["state"], "held")
        self.assertIsNone(self.q.claim("b"))
        self.assertEqual(self.q.recover(), [])
        self.q.requeue(job)
        newer = self.q.claim("a")
        self.assertEqual(newer.attempt, 2)
        self.assertNotEqual(newer.token, lease.token)
        with self.assertRaises(StaleLease):
            self.q.complete(lease, {"old": True})
        self.q.complete(newer, {"new": True})
        with self.assertRaises(StaleLease):
            self.q.complete(lease, {"new": True})
        self.assertEqual(self.q.result(job), {"new": True})

    def test_other_templates_cannot_mutate_leases_or_recoveries(self):
        other = Queue(self.root, {"labor": _validate}, clock=lambda: self.now)
        job = self.q.submit("market", {"seed": 31})
        lease = self.q.claim("a")
        for op in (other.renew, other.abandon, lambda t: other.complete(t, {})):
            with self.assertRaises(StaleLease):
                op(lease)
        self.now += 20
        self.assertEqual(other.recover(retry=True), [])
        self.assertEqual(self.q.recover(), [job])
        with self.assertRaises(Conflict):
            other.requeue(job)
        self.assertEqual(other.status(job)["state"], "held")
        self.q.requeue(job)
        self.assertEqual(self.q.claim("a").attempt, 2)

    def test_inflight_abandon_and_explicit_retry(self):
        job = self.q.submit("market", {"seed": 4})
        first = self.q.claim("a")
        self.q.abandon(first, reason="runner disconnected")
        self.assertEqual(self.q.status(job)["reason"], "runner disconnected")
        self.assertIsNone(self.q.claim("b"))
        self.q.requeue(job)
        second = self.q.claim("b")
        self.q.abandon(second, retry=True, reason="stopped before startup")
        third = self.q.claim("c")
        self.now += 11
        self.assertEqual(self.q.recover(retry=True), [job])
        fourth = self.q.claim("d")
        self.assertEqual(fourth.attempt, 4)
        for lease in (first, second, third):
            with self.assertRaises(StaleLease):
                self.q.abandon(lease)

    def test_no_blind_overwrite_when_expiry_races_commit(self):
        job = self.q.submit("labor", {"seed": 5})
        old = self.q.claim("a")
        real = os.link
        def before_link(source, target, **kwargs):
            with patch("lab.queueing.os.link", real):
                self.now += 10
                self.q.recover(retry=True)
                self.q.complete(self.q.claim("b"), {"worker": 2})
            real(source, target, **kwargs)
        with patch("lab.queueing.os.link", before_link):
            with self.assertRaises(StaleLease):
                self.q.complete(old, {"worker": 1})
        self.assertEqual(self.q.result(job), {"worker": 2})

    def test_atomicity_failure_closed(self):
        job = self.q.submit("market", {"seed": 6})
        with patch("lab.queueing.os.link", side_effect=OSError(errno.ENOTSUP, "no links")):
            with self.assertRaises(AtomicityError):
                self.q.claim("a")
        self.assertEqual(self.q.status(job)["state"], "pending")
        self.assertEqual(self.q.claim("b").attempt, 1)

    def test_reject_invalid_requests(self):
        for invalid in ("", " ", "anon", "anonymous", "unknown", None, "../x", "a/b", r"a\b", "a:b"):
            with self.assertRaises(ValueError):
                self.q.claim(invalid)
        for invalid in ("", ".", "..", "../x", "0"*63, "A"*64, "0"*64+"\n"):
            with self.assertRaises(ValueError):
                self.q.status(invalid)
        with self.assertRaises(KeyError):
            self.q.status("0"*64)
        for invalid in ("custom", "steady", "../market", "Market"):
            with self.assertRaises(ValueError):
                self.q.submit(invalid, {"seed": 1})
        for invalid in ({"seed": True}, {"seed": "../x"}, {"seed": 1, "command": "x"}):
            with self.assertRaises(ValueError):
                self.q.submit("market", invalid)
        for seconds in (False, 0, -1, float("inf"), float("nan"), 1 << 1100):
            with self.assertRaises(ValueError):
                Queue(self.root, {"market": _validate}, lease_seconds=seconds)
        with self.assertRaises(ValueError):
            self.q.recover(retry="False")
        self.assertIsNone(self.q.claim("good"))

    def test_json_limits_and_revalidation(self):
        raw = Queue(self.root, {"market": lambda params: None})
        with patch("lab.queueing.json.dumps", side_effect=AssertionError("payload assembled before size check")):
            with self.assertRaises(ValueError):
                raw.submit("market", {"samples": ["x" * 20000] * 4})
        oversized = {"body": "x" * 1_100_000}
        nested = {"x": 1}
        for _ in range(30):
            nested = {"value": nested}
        bad = [None, [], {1: "a"}, {"x": float("nan")}, {"x": -float("inf")},
               {"x": (1, 2)}, {"x": "\udfff"}, oversized, nested]
        for value in bad:
            with self.assertRaises(ValueError):
                raw.submit("market", value)
        job = self.q.submit("market", {"seed": 7})
        lease = self.q.claim("a")
        for value in bad:
            with self.assertRaises(ValueError):
                self.q.complete(lease, value)
        self.assertIsNone(self.q.result(job))
        raw.submit("market", {"seed": "unsupported"})
        with self.assertRaises(ValueError):
            self.q.claim("b")

    def test_no_link_traversal_or_corrupt_event_fallback(self):
        job = self.q.submit("market", {"seed": 8})
        self.q.claim("a")
        head = sorted(self.root.glob(job + ".*"))[-1]
        head.write_bytes(b"{")
        with self.assertRaises(QueueError):
            self.q.claim("b")
        target = self.root.parent / "outside"
        target.write_text("unchanged", encoding="utf-8")
        head.unlink()
        try:
            head.symlink_to(target)
        except OSError:
            self.skipTest("creating symbolic links is disabled on this node")
        with self.assertRaises(QueueError):
            self.q.status(job)
        self.assertEqual(target.read_text(encoding="utf-8"), "unchanged")


if __name__ == "__main__":
    unittest.main()
