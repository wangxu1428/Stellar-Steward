import unittest

from research.matched65 import paired


class PairedTests(unittest.TestCase):
    def test_summary(self):
        rows = [
            {"seed": "s", "seat": 1, "arm": 0, "iron": True, "win": True, "score": 7},
            {"seed": "s", "seat": 1, "arm": 1, "iron": False, "win": False, "score": 2},
            {"seed": "s", "seat": 2, "arm": 0, "iron": False, "win": True, "score": 4},
            {"seed": "s", "seat": 2, "arm": 1, "iron": True, "win": False, "score": 9},
            {"seed": "t", "seat": 3, "arm": 0, "iron": True, "win": True, "score": 5},
            {"seed": "t", "seat": 3, "arm": 1, "iron": False, "win": True, "score": 5},
        ]
        self.assertEqual(
            paired(rows),
            {
                "n": 3,
                "iron_wins": 2,
                "other_wins": 2,
                "gain": 1,
                "loss": 1,
                "delta": 10,
            },
        )

    def test_invalid_inputs(self):
        base = {"seed": 1, "seat": 1, "arm": 0, "iron": True, "win": False, "score": 1}
        cases = [
            [base],
            [base, {**base, "arm": 0}],
            [base, {**base, "arm": 1, "iron": True}],
            [{**base, "score": -1}, {**base, "arm": 1, "iron": False}],
            [{**base, "arm": True}, {**base, "arm": 1, "iron": False}],
            [{**base, "win": 1}, {**base, "arm": 1, "iron": False}],
            [{**base, "seat": []}, {**base, "arm": 1, "iron": False}],
        ]
        for rows in cases:
            with self.subTest(rows=rows):
                with self.assertRaises(ValueError):
                    paired(rows)

    def test_empty(self):
        self.assertEqual(
            paired([]),
            {
                "n": 0,
                "iron_wins": 0,
                "other_wins": 0,
                "gain": 0,
                "loss": 0,
                "delta": 0,
            },
        )


if __name__ == "__main__":
    unittest.main()
