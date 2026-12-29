"""Infer bounds for unknown pre-clamp net flow at month end."""


def interval(x):
    """Return the closed interval of unknown flow consistent with x."""
    keys = {"opening", "closing", "cap", "net"}
    if type(x) is not dict or set(x) != keys:
        raise ValueError("expected exactly opening, closing, cap, and net")
    if any(type(x[k]) is not int for k in keys):
        raise ValueError("all values must be integers")
    opening, closing, cap, net = (x[k] for k in ("opening", "closing", "cap", "net"))
    if cap <= 0 or not 0 <= opening <= cap or not 0 <= closing <= cap:
        raise ValueError("inventory values are outside their valid range")
    if closing == 0:
        return {"low": None, "high": -opening - net}
    if closing == cap:
        return {"low": cap - opening - net, "high": None}
    value = closing - opening - net
    return {"low": value, "high": value}
