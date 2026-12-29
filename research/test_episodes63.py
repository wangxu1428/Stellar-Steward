import unittest

from research.episodes63 import spells


def row(m, a, left=1, r=2):
    return {"run": "x", "left": left, "right": r, "month": m, "active": a}


class Tests(unittest.TestCase):
    def test_bounded_duration_and_counts(self):
        self.assertEqual(
            spells([row(0, False), row(1, True), row(2, True), row(3, False)]),
            {
                "starts": 1,
                "stops": 1,
                "peace": 1,
                "war": 2,
                "gaps": 0,
                "durations": [2],
            },
        )

    def test_gap_does_not_fill(self):
        self.assertEqual(
            spells([row(0, False), row(2, True), row(3, False)]),
            {"starts": 0, "stops": 1, "peace": 0, "war": 1, "gaps": 1, "durations": []},
        )

    def test_reversed_pair_same_month_rejected(self):
        with self.assertRaises(ValueError):
            spells([row(1, True), row(1, False, 2, 1)])

    def test_open_spell_excluded(self):
        self.assertEqual(
            spells([row(0, False), row(1, True), row(2, True)])["durations"], []
        )

    def test_empty_and_invalid_rejected(self):
        for rs in ([], [row(True, False)], [row(0, 1)]):
            with self.assertRaises(ValueError):
                spells(rs)


if __name__ == "__main__":
    unittest.main()
