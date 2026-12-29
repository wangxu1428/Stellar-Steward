from collections import defaultdict


def spells(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be non-empty")
    groups = defaultdict(dict)
    for x in rows:
        if not isinstance(x, dict):
            raise ValueError("row must be dict")
        try:
            run, left, r, m, a = (
                x[k] for k in ("run", "left", "right", "month", "active")
            )
        except KeyError as e:
            raise ValueError("missing field") from e
        if (
            not isinstance(run, str)
            or type(left) is not int
            or type(r) is not int
            or left < 0
            or r < 0
            or left == r
            or type(m) is not int
            or m < 0
            or type(a) is not bool
        ):
            raise ValueError("invalid row")
        t = groups[(run, min(left, r), max(left, r))]
        if m in t:
            raise ValueError("duplicate month")
        t[m] = a
    starts = stops = peace = war = gaps = 0
    durations = []
    for t in groups.values():
        ms = sorted(t)
        ss = [t[m] for m in ms]
        for i in range(1, len(ms)):
            if ms[i] != ms[i - 1] + 1:
                gaps += 1
                continue
            b, a = ss[i - 1], ss[i]
            if not b and a:
                starts += 1
            if b and not a:
                stops += 1
            if b:
                war += 1
            else:
                peace += 1
        i = 0
        while i < len(ms):
            if not ss[i]:
                i += 1
                continue
            j = i
            while j + 1 < len(ms) and ms[j + 1] == ms[j] + 1 and ss[j + 1]:
                j += 1
            if (
                i > 0
                and ms[i] == ms[i - 1] + 1
                and not ss[i - 1]
                and j + 1 < len(ms)
                and ms[j + 1] == ms[j] + 1
                and not ss[j + 1]
            ):
                durations.append(j - i + 1)
            i = j + 1
    return {
        "starts": starts,
        "stops": stops,
        "peace": peace,
        "war": war,
        "gaps": gaps,
        "durations": sorted(durations),
    }
