"""Tests for verdict comparison."""

import unittest

from research.verdict66 import compare


class CompareTests(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(
            compare(
                {"a": "score", "b": "tie", "c": "solo"},
                {"a": "lost", "b": "special", "c": "solo"},
            ),
            {"n": 3, "base": 2, "wins": 2, "gain": 1, "loss": 1},
        )

    def test_non_winning_states(self):
        states = {name: name for name in ("tie", "lost", "unresolved")}
        self.assertEqual(
            compare(states, states),
            {"n": 3, "base": 0, "wins": 0, "gain": 0, "loss": 0},
        )

    def test_rejects_invalid_inputs(self):
        invalid = [
            (None, {"a": "tie"}),
            ({}, {}),
            ({"a": "tie"}, {"b": "tie"}),
            ({"a": "Tie"}, {"a": "tie"}),
            ({"a": 1}, {"a": "tie"}),
        ]
        for before, after in invalid:
            with self.subTest(before=before, after=after):
                with self.assertRaises(ValueError):
                    compare(before, after)


if __name__ == "__main__":
    unittest.main()
