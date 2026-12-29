"""Stable priority-based topological ordering."""


def ordered(nodes, deps, scores):
    """Return a priority-ordered topological sort, or raise ValueError."""
    if not isinstance(nodes, list) or any(
        not isinstance(n, str) or not n for n in nodes
    ):
        raise ValueError("nodes must be a list of non-empty strings")
    if len(set(nodes)) != len(nodes):
        raise ValueError("nodes must be unique")
    if not isinstance(deps, dict) or not isinstance(scores, dict):
        raise ValueError("deps and scores must be dictionaries")
    known = set(nodes)
    if any(k not in known for k in deps) or any(k not in known for k in scores):
        raise ValueError("deps and scores may only name known nodes")
    if any(not isinstance(v, list) for v in deps.values()):
        raise ValueError("each dependency list must be a list")
    if any(not isinstance(s, int) or isinstance(s, bool) for s in scores.values()):
        raise ValueError("scores must be integers")
    position = {node: i for i, node in enumerate(nodes)}
    prerequisites = {}
    for node in nodes:
        required = deps.get(node, [])
        if any(not isinstance(item, str) or item not in known for item in required):
            raise ValueError("dependencies must reference known nodes")
        prerequisites[node] = set(required)
    result, remaining = [], set(nodes)
    while remaining:
        available = [
            n for n in nodes if n in remaining and not prerequisites[n] & remaining
        ]
        if not available:
            raise ValueError("dependency cycle")
        chosen = min(available, key=lambda n: (-scores.get(n, 0), position[n]))
        result.append(chosen)
        remaining.remove(chosen)
    return result
