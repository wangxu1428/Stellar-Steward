"""Unit tests for opponents66.select."""

import unittest

from research.opponents66 import select


class SelectTests(unittest.TestCase):
    def test_ranks_average_then_peak_then_genes(self):
        history = [
            {"population": [[1], [2], [3]], "wins": [5, 4, 4]},
            {"population": [[1], [2], [3]], "wins": [1, 2, 2]},
        ]
        self.assertEqual(select(history), [[1], [2], [3]])

    def test_merges_duplicate_genomes_and_skips_zero(self):
        history = [
            {"population": [[0, 0], [1, 0], [1, 0]], "wins": [99, 2, 4]},
            {"population": [[1, 0], [0, 1]], "wins": [6, 3]},
        ]
        self.assertEqual(select(history, 5), [[1, 0], [0, 1]])

    def test_limit_and_empty_result(self):
        history = [{"population": [[0], [2], [1]], "wins": [9, 1, 1]}]
        self.assertEqual(select(history, 1), [[1]])
        self.assertEqual(select(history, 0), [])

    def test_invalid_history_and_shape(self):
        invalid = [
            [],
            [{"population": [[1]], "wins": []}],
            [{"population": [[1], [2, 3]], "wins": [0, 1]}],
            [{"population": [[True]], "wins": [0]}],
            [{"population": [[1]], "wins": [-1]}],
            [{"population": [[1]], "wins": [True]}],
        ]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                select(value)
        with self.assertRaises(ValueError):
            select([{"population": [], "wins": []}], -1)


if __name__ == "__main__":
    unittest.main()
