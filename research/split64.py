import collections

_FIELDS = frozenset(("seed", "seat", "arm", "won", "end", "origin", "authority"))
_UNCLEAR_ENDS = frozenset((3, 4, 6))


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def summarize(rows, key):
    if key not in ("origin", "authority") or not isinstance(rows, list) or not rows:
        raise ValueError("invalid input")
    pairs = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != _FIELDS:
            raise ValueError("invalid row")
        if any(not _is_int(row[f]) for f in ("seed", "seat", "arm", "won", "end")):
            raise ValueError("invalid integer")
        if (
            row["arm"] not in (0, 1)
            or row["won"] not in (0, 1)
            or not 1 <= row["end"] <= 6
        ):
            raise ValueError("invalid value")
        if any(
            not isinstance(row[f], str) or not row[f] for f in ("origin", "authority")
        ):
            raise ValueError("invalid text")
        if row["end"] in _UNCLEAR_ENDS and row["won"]:
            raise ValueError("winner on no-winner end")
        arms = pairs.setdefault((row["seed"], row["seat"]), {})
        if row["arm"] in arms:
            raise ValueError("duplicate arm")
        arms[row["arm"]] = row
    if any(set(a) != {0, 1} for a in pairs.values()):
        raise ValueError("incomplete pair")
    result = collections.OrderedDict()
    for a in pairs.values():
        base, trial = a[0], a[1]
        if (base["origin"], base["authority"]) != (trial["origin"], trial["authority"]):
            raise ValueError("mismatch")
        out = result.setdefault(
            base[key],
            {"n": 0, "base": 0, "trial": 0, "plus": 0, "minus": 0, "unclear": 0},
        )
        out["n"] += 1
        out["base"] += base["won"]
        out["trial"] += trial["won"]
        if trial["won"] and not base["won"]:
            out["plus"] += 1
        elif base["won"] and not trial["won"]:
            out["minus"] += 1
        if base["end"] in _UNCLEAR_ENDS or trial["end"] in _UNCLEAR_ENDS:
            out["unclear"] += 1
    return dict(result)
