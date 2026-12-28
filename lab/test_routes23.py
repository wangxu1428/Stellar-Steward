import random
import unittest

from . import routes23 as r


class RouteTests(unittest.TestCase):
    def test_pending_is_not_unreachable(self):
        graph = {0: [(1, 1)], 1: [(2, 1)], 2: []}
        index = r.RouteIndex(graph, [({0}, [0, 2, 2])])
        task = index.closure(1, 0)
        self.assertIsNone(task.advance(0))
        self.assertIsNone(task.advance(1))
        self.assertEqual(task.advance(1), ((0, 0), None, None))
        self.assertEqual(task.pops, 2)
        self.assertEqual(task.advance(0), ((0, 0), None, None))
        with self.assertRaises(ValueError):
            task.advance(-1)
        with self.assertRaises(ValueError):
            index.closure(2, 0)

    def test_snapshot_isolation_ties_and_parallel_links(self):
        graph = {0: [(2, 2), (2, 1)], 1: [(2, 1)], 2: [(0, 1)], 3: []}
        yards = {1, 0}
        targets = [2, 2, 3]
        index = r.RouteIndex(graph, [(yards, targets), (set(), [0])])
        graph[1].clear()
        targets.clear()
        yards.clear()
        self.assertEqual(index.base, ((1, 0), (1, 0), None, None))
        self.assertEqual(index.closure(1, 2).advance(0), index.base)
        self.assertEqual(index.closure(2, 0).advance(), ((1, 1), (1, 1), None, None))
        self.assertEqual(index.closure(0, 2).advance(), index.closure(2, 0).advance())

    def test_resume_multiple_targets_and_all_cuts(self):
        rng = random.Random(239)
        for n in range(2, 21):
            graph = {u: [(v, rng.randrange(1, 6)) for v in range(n)
                         if u != v and rng.random() < .27] for u in range(n)}
            groups = [({0, n-1}, list(graph)), ({1}, list(reversed(graph)))]
            index = r.RouteIndex(graph, groups)
            self.assertEqual(index.base, r.full(graph, groups))
            for a, b in index.links:
                cut = {u: [(v, w) for v, w in adj if {u, v} != {a, b}]
                       for u, adj in graph.items()}
                task = index.closure(a, b)
                while True:
                    old = task.pops
                    answer = task.advance(3)
                    self.assertLessEqual(task.pops - old, 3)
                    if answer is not None:
                        break
                    self.assertGreater(task.pops, old)
                self.assertEqual(answer, r.full(cut, groups))

    def test_invalid_snapshot(self):
        with self.assertRaises(ValueError):
            r.RouteIndex({0: [(1, 0)], 1: []}, [])
        with self.assertRaises(ValueError):
            r.RouteIndex({0: []}, [(set(), [1])])
