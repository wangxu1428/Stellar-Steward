import unittest
import numpy as np
from . import frozen23 as f
from . import linked22 as l
from .test_linked22 import fixture


class FrozenTests(unittest.TestCase):
    def setUp(self):
        self.p = l.Planner()
        self.raw = fixture()

    def test_month_boundary_and_isolation(self):
        expected = self.p.full(self.raw)
        month = f.FrozenMonth(self.p, self.raw)
        first = month.fork('baseline')
        self.raw['stock'][:] = 1
        other = month.fork('no_market')
        self.assertTrue(np.shares_memory(first['stock'], other['stock']))
        self.assertFalse(np.shares_memory(first['cap'], other['cap']))
        self.assertFalse(np.shares_memory(first['stock'], self.raw['stock']))
        with self.assertRaises(ValueError):
            first['stock'][0, 0] = 123
        with self.assertRaises(ValueError):
            first['stock'].setflags(write=True)
        with self.assertRaises(ValueError):
            other['cap'].setflags(write=True)
        self.assertIsNot(first['stock'], other['stock'])
        first['stock'] = first['stock'].reshape(-1)
        first.clear()
        f.replay.check(self.p._recompute(month.fork('baseline')), expected)
        following = f.FrozenMonth(self.p, self.raw)
        self.assertTrue((following.fork('baseline')['stock'] == 1).all())
        f.replay.check(self.p._recompute(month.fork('baseline')), expected)

    def test_all_policies_and_payload(self):
        base = f.prepare(self.p, self.raw, False)
        forks = f.prepare(self.p, self.raw, True)
        self.assertEqual(len(forks), len(f.POLICIES))
        self.assertLess(f.payload(forks), f.payload(base))
        np.testing.assert_array_equal(f.evaluate(self.p, forks), f.evaluate(self.p, base))
        self.assertEqual(set(forks[0]), set(l.FIELDS))
        for a, b in zip(forks, base):
            f.replay.check(self.p._recompute(a), self.p._recompute(b))

    def test_reject_invalid_state(self):
        self.raw['target'][0, 0] = 3
        for shared in (True, False):
            with self.assertRaises(ValueError):
                f.prepare(self.p, self.raw, shared)
