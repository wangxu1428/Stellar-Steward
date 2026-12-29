"""Counterexample tests for paired63."""

import unittest

from research.paired63 import compare


class CompareTests(unittest.TestCase):
    def test_ties_and_unfinished_are_excluded(self):
        rows = [
            {"pair": "a", "reference": "win", "trial": "loss", "note": 1},
            {"pair": "b", "reference": "tie", "trial": "win"},
            {"pair": "c", "reference": "loss", "trial": "unfinished"},
        ]
        result = compare(rows)
        self.assertEqual((result["total"], result["excluded"]), (3, 2))
        self.assertEqual(result["reference_only"], 1)
        self.assertEqual(result["delta"], -1.0)

    def test_no_disagreement_has_probability_one(self):
        result = compare(
            [
                {"pair": "a", "reference": "win", "trial": "win"},
                {"pair": "b", "reference": "loss", "trial": "loss"},
            ]
        )
        self.assertEqual(result["p_value"], 1.0)
        self.assertEqual(result["delta"], 0.0)

    def test_invalid_empty_duplicate_and_unknown_rejected(self):
        for rows in (
            [],
            [
                {"pair": "x", "reference": "win", "trial": "loss"},
                {"pair": "x", "reference": "loss", "trial": "win"},
            ],
            [{"pair": "x", "reference": "maybe", "trial": "win"}],
        ):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                compare(rows)


if __name__ == "__main__":
    unittest.main()
