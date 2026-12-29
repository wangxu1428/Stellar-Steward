"""Deterministic leakage-safe split."""

import math
from copy import deepcopy

REQ = frozenset(
    [
        "authority",
        "origin",
        "stock",
        "cash",
        "initial",
        "net",
        "traditions",
        "conversion",
        "bonus",
        "vacancies",
        "shipyards",
        "ship_wait",
        "site_wait",
        "starbases",
        "base_limit",
    ]
)
ALLOW = REQ | {"market", "doctrine"}


def _check(v):
    if isinstance(v, float) and not math.isfinite(v):
        raise ValueError("non-finite")
    if isinstance(v, dict):
        if any(not isinstance(k, str) for k in v):
            raise ValueError("non-string key")
        for x in v.values():
            _check(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            _check(x)
    elif v is not None and not isinstance(v, (str, int, float, bool)):
        raise ValueError("invalid type")


def _key(v):
    if isinstance(v, dict):
        return tuple(sorted((k, _key(x)) for k, x in v.items()))
    if isinstance(v, (list, tuple)):
        return tuple(map(_key, v))
    return v


def _read(d, n):
    s = d.get(n)
    if not isinstance(s, dict) or not isinstance(s.get("empires"), list) or not s["empires"]:
        raise ValueError(n + " needs nonempty empires")
    out = []
    seen = set()
    for e in s["empires"]:
        if not isinstance(e, dict) or not REQ <= set(e) or set(e) - ALLOW:
            raise ValueError("invalid empire fields/type")
        if not isinstance(e["authority"], str) or not isinstance(e["origin"], str):
            raise ValueError("authority/origin must be strings")
        _check(e)
        k = _key(e)
        if k in seen:
            raise ValueError("duplicate seat")
        seen.add(k)
        out.append((k, e))
    return out


def partition(data):
    """Hold out whole main authority/origin groups; second is test."""
    if not isinstance(data, dict):
        raise ValueError("data must be dictionary")
    main = _read(data, "main")
    second = _read(data, "second")
    mk = {k for k, _ in main}
    if any(k in mk for k, _ in second):
        raise ValueError("duplicate opening")
    a = data["main"].get("source")
    b = data["second"].get("source")
    if (a is not None and not isinstance(a, str)) or (b is not None and not isinstance(b, str)):
        raise ValueError("source must be string")
    if a and b and a == b:
        raise ValueError("same nonempty source")
    groups = {}
    for _, e in main:
        groups.setdefault((e["authority"], e["origin"]), []).append(e)
    names = sorted(groups)
    if len(names) < 2:
        raise ValueError("main needs two groups")
    target = len(main) / 4
    dp = {0: ()}
    for g in names:
        nxt = dict(dp)
        size = len(groups[g])
        for n, chosen in dp.items():
            m = n + size
            if m < len(main) and m not in nxt:
                nxt[m] = chosen + (g,)
        dp = nxt
    opts = [(abs(n - target), n, gs) for n, gs in dp.items() if 0 < n < len(main)]
    if not opts:
        raise ValueError("cannot split main")
    held = set(min(opts, key=lambda x: (x[0], x[1], x[2]))[2])
    tr = sorted((e for _, e in main if (e["authority"], e["origin"]) not in held), key=_key)
    va = sorted((e for _, e in main if (e["authority"], e["origin"]) in held), key=_key)
    return {
        "train": deepcopy(tr),
        "validation": deepcopy(va),
        "test": deepcopy(sorted((e for _, e in second), key=_key)),
    }
