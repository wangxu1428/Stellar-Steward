"""Lower bounds on same-faction per-type losses over one observation window."""


def _validated_counts(value, name):
    if not isinstance(value, dict):
        raise TypeError(f"{name} must be a dict")
    for key, count in value.items():
        if not isinstance(key, str):
            raise TypeError(f"{name} keys must be strings")
        if not key:
            raise ValueError(f"{name} keys must not be empty")
        if isinstance(count, bool) or not isinstance(count, int):
            raise TypeError(f"{name} counts must be integers, not bool")
        if count < 0:
            raise ValueError(f"{name} counts must be non-negative")
    return value


def bounds(before, after, built=None):
    """Return per-type non-negative loss lower bounds for one window."""
    before = _validated_counts(before, "before")
    after = _validated_counts(after, "after")
    if built is None:
        built = {}
    built = _validated_counts(built, "built")
    return {
        kind: max(0, before.get(kind, 0) + built.get(kind, 0) - after.get(kind, 0))
        for kind in before.keys() | after.keys() | built.keys()
    }
