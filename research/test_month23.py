import unittest
import numpy as np
from . import linked22 as l, replay22
from .month23 import Monthly
from .test_linked22 import fixture


class Settlements(unittest.TestCase):
    def test_lane_closure_changes_eligibility_without_changing_cash_dates(self):
        x = fixture()
        c = Monthly(l.Planner(), range(3), x)
        x['yard'][0, 0] = 0
        c.settle(range(3), x)
        self.assertEqual(c.mode, 'shift')
        self.assertFalse(c._state['reinforce'][0,1,0])
        replay22.check(c.snapshot(), c.planner.full(x))
        x['yard'][0, 0] = 2
        c.settle(range(3), x)
        self.assertEqual(c.mode, 'rescheduled')
        replay22.check(c.snapshot(), c.planner.full(x))

    def test_forward_reverse_and_reschedule(self):
        p = l.Planner()
        old = fixture()
        ids = [12, 13, 14]
        cache = Monthly(p, ids, old)
        raw = fixture()
        raw['stock'][0] += 1
        raw['target'][1] = 0
        raw['demand'][2] = [4000, 3200, 12]
        raw['net'][2] = -1
        for packed in (True, False):
            for frame in (raw, old):
                counts = cache.settle(ids, frame, packed=packed)
                self.assertEqual(cache.mode, 'shift')
                self.assertEqual(counts['construction'], 0)
                self.assertEqual(counts['reinforce'], 3)
                replay22.check(cache.snapshot(), p.full(frame))
        raw['yard'][1] = [2, 6, 90, 60]
        cache.settle(ids, raw)
        self.assertEqual(cache.mode, 'rescheduled')
        replay22.check(cache.snapshot(), p.full(raw))
        raw['yard'][0] = [1, 4, 0, 0]
        cache.update(ids, raw)
        cache.settle(ids, old)
        replay22.check(cache.snapshot(), p.full(old))

    def test_validation_is_atomic(self):
        raw = fixture()
        cache = Monthly(l.Planner(), range(3), raw)
        before = cache.snapshot()
        raw['sites'][0, 0] = 4
        for ids in (range(3), [1, 0, 2]):
            with self.assertRaises(ValueError):
                cache.settle(ids, raw)
            replay22.check(cache.snapshot(), before)

    def test_random_signed_and_limits(self):
        p = l.Planner()
        rng = np.random.default_rng(2304)
        ids = range(11)
        x = fixture(len(ids))
        c = Monthly(p, ids, x)
        for i in range(45):
            for k, w in l.FIELDS.items():
                if k == 'yard' and i % 7:
                    continue
                high = l.LIMIT[k]
                x[k] = rng.integers(-high if k == 'net' else 0, high+1,
                                    size=(len(ids),w), dtype=np.int64)
                x[k][0] = high
                x[k][-1] = 0
            if i % 3 == 0:
                x['net'][0] = -l.LIMIT['net']
            c.settle(ids, x)
            replay22.check(c.snapshot(), p.full(x))
            self.assertEqual(c.decision(0), l.Cache(p, ids, x).decision(0))

    def test_single_row_path_unmodified(self):
        p = l.Planner()
        x = fixture(1)
        c = Monthly(p, [1], x)
        for turns in (0, 1, 24):
            x['stock'][0, -1] = turns * 100
            x['cap'][:] = 0
            c.settle([1], x)
            replay22.check(c.snapshot(), p.full(x))
