"""Reuse shortest-path witnesses for independent two-way hyperlane cuts.

Build a fresh index for each graph, yard ownership and fleet snapshot. A cut
only removes links from that snapshot. If a chosen path survives, no competitor
can become cheaper, even with ties between yards. Responses follow fleet order.
Lengths are geometric millionths. This does not predict game arrival dates.
"""
from heapq import heappop, heappush
from statistics import median
from time import perf_counter_ns

from . import lanes21


def _link(a, b):
    return (a, b) if a < b else (b, a)


def full(edges, groups):
    answers = []
    for yards, targets in groups:
        best = lanes21.nearest(edges, yards, targets)
        answers.extend(best[t] for t in targets)
    return tuple(answers)


class _Search:
    """One reverse Dijkstra search. Only the initial index needs predecessors."""
    def __init__(self, yards, target, cut=None):
        self.yards = yards
        self.cut = cut
        self.heap = [(0, target)] if yards else []
        self.best = {target: 0}
        self.next = {}
        self.answer = None

    def step(self, rev):
        distance, u = heappop(self.heap)
        if self.best[u] != distance:
            return
        if u in self.yards:
            self.answer = distance, u
            self.heap.clear()
            return
        for v, weight in rev[u]:
            if self.cut is not None and _link(u, v) == self.cut:
                continue
            score = distance + weight
            if v not in self.best or score < self.best[v]:
                self.best[v] = score
                if self.cut is None:
                    self.next[v] = u
                heappush(self.heap, (score, v))


class RouteIndex:
    """Immutable input snapshot. Independent cuts can be evaluated in any order."""
    def __init__(self, edges, groups):
        self._rev = lanes21.reverse(edges)
        self.links = frozenset(_link(u, v) for u, adj in edges.items() for v, _ in adj)
        self._affected = {}
        by_goal = {}
        base = []
        for yards, targets in groups:
            yards = frozenset(yards)
            if not yards.issubset(edges.keys()):
                raise ValueError('Unknown yard')
            for goal in targets:
                if goal not in edges:
                    raise ValueError('Unknown fleet destination')
                by_goal.setdefault((yards, goal), []).append(len(base))
                base.append(None)
        for (yards, goal), slots in by_goal.items():
            search = _Search(yards, goal)
            while search.heap:
                search.step(self._rev)
            if search.answer is None:
                continue
            for slot in slots:
                base[slot] = search.answer
            u = search.answer[1]
            while u != goal:
                v = search.next[u]
                self._affected.setdefault(_link(u, v), []).append((yards, goal, slots))
                u = v
        self.base = tuple(base)

    def closure(self, a, b):
        cut = _link(a, b)
        if cut not in self.links:
            raise ValueError('Unknown link')
        return _Repair(self, cut)


class _Repair:
    def __init__(self, index, cut):
        self._rev = index._rev
        self._cut = cut
        self._jobs = index._affected.get(cut, ())
        self._result = list(index.base) if self._jobs else index.base
        self._at = self.pops = 0
        self._search = None

    def advance(self, budget=None):
        """At most budget heap pops across all affected fleets.

        Return None if pending. A completed tuple may contain None entries for
        unreachable fleets. An omitted budget drains the remaining queue.
        """
        if budget is not None and (type(budget) is not int or budget < 0):
            raise ValueError('Invalid search budget')
        start = self.pops
        while self._at < len(self._jobs):
            yards, goal, slots = self._jobs[self._at]
            if self._search is None:
                self._search = _Search(yards, goal, self._cut)
            while self._search.heap:
                if budget is not None and self.pops - start >= budget:
                    return None
                self._search.step(self._rev)
                self.pops += 1
            for slot in slots:
                self._result[slot] = self._search.answer
            self._at += 1
            self._search = None
        self._result = tuple(self._result)
        return self._result


def _evaluate(edges, groups, cuts, method):
    # Include each method's setup cost once per complete scenario sweep.
    if method in ('reuse', 'budget'):
        index = RouteIndex(edges, groups)
        results = []
        for a, b in cuts:
            task = index.closure(a, b)
            answer = task.advance(1 if method == 'budget' else None)
            while answer is None:
                answer = task.advance(1)
            results.append(answer)
        return results
    view = edges.copy() if method == 'full' else lanes21.reverse(edges)
    results = []
    for a, b in cuts:
        old_a, old_b = view[a], view[b]
        view[a] = [(v,w) for v,w in old_a if v != b]
        view[b] = [(v,w) for v,w in old_b if v != a]
        if method == 'full':
            results.append(full(view, groups))
        else:
            results.append(tuple(x for y,t in groups for x in lanes21.screen(view,y,t)))
        view[a], view[b] = old_a, old_b
    return results


def experiment(path):
    edges, groups, missing = lanes21.read(path)
    if missing:
        raise ValueError('Fleets outside graph')
    index = RouteIndex(edges, groups)
    if index.base != full(edges, groups):
        raise ArithmeticError('Baseline mismatch')
    links = sorted(index.links)
    expected = _evaluate(edges, groups, links, 'full')
    changed = lost = rerouted = pops = pending = 0
    for (u, v), truth in zip(links, expected):
        task = index.closure(u, v)
        value = task.advance(1)
        pending += value is None
        if value is None:
            value = task.advance()
        if value != truth:
            raise ArithmeticError('Resumed answer mismatch')
        pops += task.pops
        rerouted += task.pops > 0
        for old, new in zip(index.base, truth):
            changed += new != old
            lost += old is not None and new is None

    def bench(cuts, wanted):
        samples = {k: [] for k in ('full', 'screen', 'reuse', 'budget')}
        names = list(samples)
        for i in range(14):
            for name in names:
                start = perf_counter_ns()
                got = _evaluate(edges, groups, cuts, name)
                ns = perf_counter_ns() - start
                if got != wanted:
                    raise ArithmeticError(name)
                del got
                if i >= 2:
                    samples[name].append(ns / 1e6)
            names = names[1:] + names[:1]
        return dict(median_ms={k: median(v) for k,v in samples.items()}, ms=samples)

    return dict(stars=len(edges), fleets=len(index.base), cuts=len(links),
                comparisons=len(expected)*len(index.base), changed=changed, lost=lost,
                cuts_searched=rerouted, pending_after_one_pop=pending, heap_pops=pops,
                sweep=bench(links, expected), single=bench(links[:1], expected[:1]))


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser()
    parser.add_argument('saves', type=Path, nargs='+')
    args = parser.parse_args()
    print(json.dumps([experiment(p) for p in args.saves], allow_nan=False))
