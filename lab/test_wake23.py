import random
import unittest

from .wake23 import Clock, scan, timeline, wake


class TestWake(unittest.TestCase):
    def test_transfer_cancel_recreate_and_early_finish(self):
        clock = Clock()
        first = clock.schedule(9, 14, 'owner1')
        second = clock.schedule(9, 14, 'owner2', first)
        with self.assertRaises(ValueError):
            clock.cancel(9, first)
        clock.cancel(9, second)
        third = clock.schedule(9, 14, 'new')
        with self.assertRaises(ValueError):
            clock.schedule(9, 0, 'late correction', second)
        fourth = clock.schedule(9, 0, 'accelerated', third)
        self.assertEqual(clock.settle(), ((0, 9, fourth, 'accelerated'),))
        self.assertFalse(any(clock.settle() for _ in range(14)))
        self.assertEqual((clock.live, clock.calendar), ({}, {}))

    def test_same_tick_and_bad_replacement(self):
        clock = Clock()
        clock.settle()
        a = clock.schedule(5, 1, 'a')
        b = clock.schedule(2, 1, 'b')
        with self.assertRaises(ValueError):
            clock.schedule(5, 0, 'bad', a)
        with self.assertRaises(ValueError):
            clock.schedule(5, 2, 'collision')
        self.assertEqual(clock.settle(), ((1, 5, a, 'a'), (1, 2, b, 'b')))
        with self.assertRaises(ValueError):
            clock.cancel(5, a)

    def test_calendar_boundaries(self):
        events = [(29, 'district_complete', 'mine'), (30, 'building_complete', 'lab'),
                  (30, 'delivery', 10), (3601, 'delivery', 20)]
        for period, expected in ((1, [30, 60, 95, 3666]), (30, [1, 2, 4, 123])):
            data = timeline(events, period)
            self.assertEqual(scan(data), wake(data))
            self.assertEqual([tick for tick, _ in wake(data)], expected)

    def test_random_edits_against_live_scan(self):
        rng = random.Random(23)
        clock = Clock()
        active = {}
        for now in range(220):
            for _ in range(15 if now < 200 else 0):
                key = rng.randrange(60)
                before = active.pop(key, None)
                if before and rng.randrange(3) == 0:
                    clock.cancel(key, before[2])
                else:
                    due = now + rng.randrange(20)
                    owner = rng.randrange(5)
                    token = clock.schedule(key, due, owner, before[2] if before else None)
                    active[key] = (due, key, token, owner)
            ready = tuple(row for row in active.values() if row[0] == now)
            self.assertEqual(clock.settle(), ready)
            for row in ready:
                del active[row[1]]
            self.assertEqual(len(clock.live), len(active))
            self.assertEqual(sum(map(len, clock.calendar.values())), len(active))
        self.assertEqual(clock.calendar, {})
