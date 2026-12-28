"""One hypothetical two-way lane closure at a time on a real laboratory graph."""
from . import lanes21 as lanes


def stress(edges, groups):
    links = {tuple(sorted((a,b))) for a,v in edges.items() for b,_ in v}
    reference = [lanes.nearest(edges,y,t) for y,t in groups]
    forward = edges.copy()
    backward = lanes.reverse(edges)
    stats = dict(closures=len(links), comparisons=0, changed=0, lost=0, detour=0,
                 new_source=0, affected_closures=0)
    for a,b in sorted(links):
        removed = []
        for view in (forward,backward):
            for i,j in ((a,b),(b,a)):
                removed.append((view,i,view[i]))
                view[i] = [(v,w) for v,w in view[i] if v!=j]
        affected = False
        for (yards,targets),before in zip(groups,reference):
            want = lanes.nearest(forward,yards,targets)
            got = lanes.screen(backward,yards,targets)
            if got != [want[d] for d in targets]:
                raise ArithmeticError("Route changed after filtering")
            for d,new in zip(targets,got):
                stats['comparisons'] += 1
                old = before[d]
                if new == old:
                    continue
                if old is None or (new is not None and new[0] < old[0]):
                    raise ArithmeticError("Removing a link made a path shorter")
                affected = True
                stats['changed'] += 1
                if new is None:
                    stats['lost'] += 1
                elif new[0] > old[0]:
                    stats['detour'] += 1
                if new is not None and new[1] != old[1]:
                    stats['new_source'] += 1
        stats['affected_closures'] += int(affected)
        for view,i,old_list in removed:
            view[i] = old_list
    return stats
