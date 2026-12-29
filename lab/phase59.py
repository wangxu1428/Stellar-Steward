def classify(x):
    """Compare two same-month witnesses, a snapshot and the following pulse."""
    if type(x) is not dict:
        raise ValueError("x must be a dict")
    required = {"primary", "mirror", "snapshot", "following", "net", "step"}
    if x.keys() != required:
        raise ValueError("x must contain exactly the required keys")
    for key in ("primary", "mirror", "snapshot", "following", "net", "step"):
        if type(x[key]) is not int:
            raise ValueError("all values must be integers")
    if any(x[key] < 0 for key in ("primary", "mirror", "snapshot", "following")):
        raise ValueError("primary, mirror, snapshot, and following must be non-negative")
    if x["step"] != 1:
        raise ValueError("step must be 1")
    delta = x["snapshot"] - x["primary"]
    if x["primary"] != x["mirror"]:
        state = "conflict"
    elif delta == 0:
        state = "aligned"
    elif x["following"] == x["snapshot"] + x["net"]:
        state = "bridged"
    else:
        state = "unresolved"
    return {"delta": delta, "state": state}
