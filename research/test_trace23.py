import unittest
from .trace23 import TickWindow, sweep
from .linked22 import Planner
from .test_linked22 import fixture


class TraceTests(unittest.TestCase):
    def test_window(self):
        w = TickWindow(3)
        self.assertEqual(w.report(), {})
        for v in (10000, 900, 500, 3000):
            w.record(v)
        self.assertEqual(w.report(), dict(n=3, p50_us=0.9, p95_us=3., p99_us=3.))
        with self.assertRaises(ValueError):
            w.record(-1)
        with self.assertRaises(ValueError):
            TickWindow(0)

    def test_on_off(self):
        frames = [(range(1), fixture(1)) for _ in range(3)]
        frames[1][1]['stock'][0, 1] += 1000
        for mode in ('sample', 'packed', 'old', 'shift'):
            w, counts, edits = sweep(Planner(), [frames], mode, verify=True)
            self.assertEqual(len(w.samples), 2 if mode == 'sample' else 0)
            self.assertEqual(edits['stock'], 2)
            self.assertEqual(counts, {'full' if mode == 'old' else 'shift': 2})
