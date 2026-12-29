"""Estimate a bounded hypothetical influence amount."""

_KEYS = frozenset(("gross", "same_day", "ordinary", "day_zero", "completed", "xenophile"))

def estimate(x):
    """Hypothetical action.11 initiator credit. The responder has no such inference."""
    """Return a scaled integer estimate, or None when conditions do not match."""
    if type(x) is not dict or set(x) != _KEYS:
        raise ValueError("invalid input shape")
    if type(x["gross"]) is not int or x["gross"] < 0:
        raise ValueError("gross must be a nonnegative integer")
    if any(type(x[k]) is not bool for k in _KEYS - {"gross"}):
        raise ValueError("flags must be booleans")
    if x["same_day"] and x["ordinary"] and not x["day_zero"] and not x["completed"]:
        return min(10_000_000, max(4_000_000, x["gross"] * (15 if x["xenophile"] else 10)))
    return None
