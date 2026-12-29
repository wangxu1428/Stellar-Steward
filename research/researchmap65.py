"""Iterative prerequisite closure."""


def closure(target, requirements, owned):
    """Return unowned prerequisites in postorder; reject missing IDs and cycles."""
    if not isinstance(target, str):
        raise ValueError("target must be a string ID")
    if target in owned:
        return []
    if target not in requirements:
        raise ValueError(f"missing requirement entry: {target}")
    result, state = [], {target: 1}
    stack = [(target, iter(requirements[target]))]
    while stack:
        node, deps = stack[-1]
        try:
            dep = next(deps)
        except StopIteration:
            stack.pop()
            state[node] = 2
            if node not in owned:
                result.append(node)
            continue
        if not isinstance(dep, str):
            raise ValueError("prerequisite IDs must be strings")
        if dep in owned:
            continue
        status = state.get(dep, 0)
        if status == 1:
            raise ValueError(f"cycle detected at: {dep}")
        if status == 2:
            continue
        if dep not in requirements:
            raise ValueError(f"missing requirement entry: {dep}")
        state[dep] = 1
        stack.append((dep, iter(requirements[dep])))
    return result
