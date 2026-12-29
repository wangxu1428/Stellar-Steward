"""Compare independent layout verdicts."""

_VALID = frozenset({"score", "special", "solo", "tie", "lost", "unresolved"})
_WINS = frozenset({"score", "special", "solo"})


def compare(before, after):
    """Return sample and win-change counts for matching verdict mappings."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("before and after must be dicts")
    if not before or not after or before.keys() != after.keys():
        raise ValueError("mappings must be non-empty and have identical keys")
    if any(
        not isinstance(v, str) or v not in _VALID
        for v in (*before.values(), *after.values())
    ):
        raise ValueError("invalid verdict state")
    old_wins = {key for key, value in before.items() if value in _WINS}
    new_wins = {key for key, value in after.items() if value in _WINS}
    return {
        "n": len(before),
        "base": len(old_wins),
        "wins": len(new_wins),
        "gain": len(new_wins - old_wins),
        "loss": len(old_wins - new_wins),
    }
