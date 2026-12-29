"""Summarize funnel arrival counts by route."""


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def funnel(rows, stages):
    """Return per-route sample, level, step, and win counts."""
    if not isinstance(stages, dict) or set(stages) != {1, 2, 3}:
        raise ValueError("stages must define routes 1, 2, and 3")
    for route, limit in stages.items():
        if not _is_int(route) or not _is_int(limit) or limit < 0:
            raise ValueError("invalid stage configuration")
    try:
        iterator = iter(rows)
    except TypeError as exc:
        raise ValueError("rows must be iterable") from exc
    result, seen = {}, set()
    required = {"run", "seat", "route", "peak", "stage", "won"}
    for row in iterator:
        if not isinstance(row, dict) or not required.issubset(row):
            raise ValueError("each row must be a dict with required fields")
        run, seat, route, peak, stage, won = (
            row[k] for k in ("run", "seat", "route", "peak", "stage", "won")
        )
        if not _is_int(seat) or seat < 0:
            raise ValueError("seat must be a nonnegative int")
        if not _is_int(route) or route not in stages:
            raise ValueError("route must be 1, 2, or 3")
        if not _is_int(peak) or not 0 <= peak <= 4:
            raise ValueError("peak must be an int from 0 through 4")
        if not _is_int(stage) or not 0 <= stage <= stages[route]:
            raise ValueError("stage is out of range")
        if not isinstance(won, bool):
            raise ValueError("won must be bool")
        try:
            key = (run, seat)
            duplicate = key in seen
            if not duplicate:
                seen.add(key)
        except TypeError as exc:
            raise ValueError("run must be hashable") from exc
        if duplicate:
            raise ValueError("duplicate (run, seat)")
        if won and stage != stages[route]:
            raise ValueError("won rows must reach the final stage")
        summary = result.setdefault(
            route,
            {"n": 0, "levels": [0] * 5, "steps": [0] * (stages[route] + 1), "wins": 0},
        )
        summary["n"] += 1
        for i in range(peak + 1):
            summary["levels"][i] += 1
        for i in range(stage + 1):
            summary["steps"][i] += 1
        summary["wins"] += int(won)
    return result
