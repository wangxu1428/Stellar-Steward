import unittest

from research.funnel65 import funnel


class FunnelTests(unittest.TestCase):
    def test_counts_and_present_routes(self):
        rows = [
            {"run": "a", "seat": 0, "route": 1, "peak": 2, "stage": 2, "won": False},
            {"run": "a", "seat": 1, "route": 1, "peak": 4, "stage": 4, "won": True},
            {"run": "b", "seat": 0, "route": 2, "peak": 0, "stage": 1, "won": False},
        ]
        self.assertEqual(
            funnel(rows, {1: 4, 2: 2, 3: 5}),
            {
                1: {
                    "n": 2,
                    "levels": [2, 2, 2, 1, 1],
                    "steps": [2, 2, 2, 1, 1],
                    "wins": 1,
                },
                2: {"n": 1, "levels": [1, 0, 0, 0, 0], "steps": [1, 1, 0], "wins": 0},
            },
        )

    def test_empty(self):
        self.assertEqual(funnel([], {1: 4, 2: 2, 3: 5}), {})

    def test_invalid_values(self):
        base = {"run": "x", "seat": 0, "route": 1, "peak": 0, "stage": 0, "won": False}
        for change in [
            {"seat": -1},
            {"seat": True},
            {"route": 4},
            {"route": True},
            {"peak": 5},
            {"peak": False},
            {"stage": 5},
            {"stage": False},
            {"won": 1},
            {"won": True},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                funnel([dict(base, **change)], {1: 4, 2: 2, 3: 5})

    def test_duplicate(self):
        row = {"run": "x", "seat": 0, "route": 1, "peak": 0, "stage": 0, "won": False}
        with self.assertRaises(ValueError):
            funnel([row, dict(row)], {1: 4, 2: 2, 3: 5})

    def test_unhashable_run(self):
        row = {"run": [], "seat": 0, "route": 1, "peak": 0, "stage": 0, "won": False}
        with self.assertRaises(ValueError):
            funnel([row], {1: 4, 2: 2, 3: 5})

    def test_won_must_be_final(self):
        row = {"run": "x", "seat": 0, "route": 1, "peak": 0, "stage": 3, "won": True}
        with self.assertRaises(ValueError):
            funnel([row], {1: 4, 2: 2, 3: 5})


if __name__ == "__main__":
    unittest.main()
