"""Exact paired binary comparison with explicit exclusions."""

from math import comb


def compare(rows):
    """Compare paired win/loss results; exclude ties and unfinished pairs.

    Returns exact two-sided McNemar probability and trial-minus-reference
    win-rate difference among eligible pairs.
    """
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a non-empty list")
    seen = set()
    total = len(rows)
    excluded = both = neither = trial_only = reference_only = 0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("each row must be a dict")
        pair = row.get("pair")
        if not isinstance(pair, str):
            raise ValueError("pair must be a string")
        if pair in seen:
            raise ValueError("pair values must be unique")
        seen.add(pair)
        ref, trial = row.get("reference"), row.get("trial")
        if ref not in ("win", "loss", "tie", "unfinished") or trial not in (
            "win",
            "loss",
            "tie",
            "unfinished",
        ):
            raise ValueError("unknown result")
        if ref not in ("win", "loss") or trial not in ("win", "loss"):
            excluded += 1
        elif ref == trial == "win":
            both += 1
        elif ref == trial == "loss":
            neither += 1
        elif trial == "win":
            trial_only += 1
        else:
            reference_only += 1
    n = trial_only + reference_only
    if n == 0:
        p_value = 1.0
    else:
        tail = min(trial_only, reference_only)
        p_value = min(1.0, 2 * sum(comb(n, i) for i in range(tail + 1)) / (2**n))
    eligible = both + neither + trial_only + reference_only
    delta = None if eligible == 0 else (trial_only - reference_only) / eligible
    return {
        "total": total,
        "excluded": excluded,
        "both": both,
        "neither": neither,
        "trial_only": trial_only,
        "reference_only": reference_only,
        "p_value": p_value,
        "delta": delta,
    }
