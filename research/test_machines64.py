import unittest

from research.machines64 import LARGE, SMALL, Hulls, arrivals, next_check, reconcile


class Machines(unittest.TestCase):
    def test_new_hub_and_reinforcement(self):
        self.assertEqual(arrivals(4, 0, 6), Hulls(104, 220))
        for difficulty, count in ((3, 1), (4, 2), (5, 2), (6, 3)):
            self.assertEqual(arrivals(0, 1, difficulty), Hulls(5 * count, 10 * count))
        with self.assertRaises(ValueError):
            arrivals(5, 0, 0)

    def test_checks_are_not_spawns(self):
        self.assertEqual(next_check(2, 2000, False), (2051, 1300, 1500))
        self.assertEqual(next_check(5, 2000, False), (2051, 1600, 1800))
        self.assertEqual(next_check(4, 2001, False), (2050, 300, 300))
        self.assertEqual(next_check(3, 12, True), (2050, 300, 300))
        with self.assertRaises(ValueError):
            next_check(1, 100, False)

    def test_same_inventory_can_hide_losses(self):
        a = arrivals(1, 0, 6)
        b = arrivals(0, 1, 6)
        self.assertIsNone(reconcile(a, a, b, only_battle=True)["losses"])
        self.assertIsNone(reconcile(a, a, b, closed=True)["losses"])
        row = reconcile(a, a, b, closed=True, only_battle=True, simulated=Hulls(14, 33))
        self.assertEqual(row["losses"], {LARGE: 15, SMALL: 30})
        self.assertEqual(row["predicted_minus_observed"], {LARGE: -1, SMALL: 3})
        with self.assertRaises(ValueError):
            reconcile(Hulls(0, 0), a, b, closed=True, only_battle=True)
