"""Unit tests for opening-level paired evaluation."""

import unittest

from research.metrics60 import paired


class PairedTests(unittest.TestCase):
    def test_small_all_flat(self):
        result = paired([4, 8], [4, 8], draws=11)
        self.assertEqual(
            result,
            {
                "n": 2,
                "wins": 0,
                "ties": 2,
                "losses": 0,
                "mean_delta": 0.0,
                "median_delta": 0.0,
                "ci95": [0.0, 0.0],
                "worst_delta": 0,
            },
        )

    def test_positive_negative_cancellation(self):
        result = paired([0, 0], [3, -3], draws=200)
        self.assertEqual(result["mean_delta"], 0)
        self.assertEqual(result["median_delta"], 0)
        self.assertEqual((result["wins"], result["ties"], result["losses"]), (1, 0, 1))
        self.assertEqual(result["worst_delta"], -3)

    def test_replay_and_input_unchanged(self):
        base, trial = [10, -2, 7, 1], [12, -4, 9, 4]
        bc, tc = base[:], trial[:]
        first = paired(base, trial, seed=9, draws=300)
        self.assertEqual(first, paired(base, trial, seed=9, draws=300))
        self.assertEqual(base, bc)
        self.assertEqual(trial, tc)

    def test_rejects_invalid_input(self):
        for args in (
            ([], []),
            ([1], []),
            ([True], [1]),
            ([float("nan")], [1]),
            ([1], [float("inf")]),
            ((1,), [1]),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                paired(*args)
        with self.assertRaises(ValueError):
            paired([1], [2], draws=0)


if __name__ == "__main__":
    unittest.main()
