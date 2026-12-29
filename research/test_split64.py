import unittest

from research.split64 import summarize


class T(unittest.TestCase):
    def r(self, s, a, w, e=1, o="o", u="a"):
        return {
            "seed": s,
            "seat": 0,
            "arm": a,
            "won": w,
            "end": e,
            "origin": o,
            "authority": u,
        }

    def test_counts(self):
        self.assertEqual(
            summarize(
                [self.r(1, 0, 0), self.r(1, 1, 1), self.r(2, 0, 1), self.r(2, 1, 0)],
                "origin",
            )["o"],
            {"n": 2, "base": 1, "trial": 1, "plus": 1, "minus": 1, "unclear": 0},
        )

    def test_group(self):
        self.assertEqual(
            set(
                summarize(
                    [
                        self.r(1, 0, 0, o="x", u="a"),
                        self.r(1, 1, 1, o="x", u="a"),
                        self.r(2, 0, 0, o="y", u="b"),
                        self.r(2, 1, 0, o="y", u="b"),
                    ],
                    "authority",
                )
            ),
            {"a", "b"},
        )

    def test_unclear(self):
        self.assertEqual(
            summarize(
                [
                    self.r(1, 0, 0, 4),
                    self.r(1, 1, 0),
                    self.r(2, 0, 0, 6),
                    self.r(2, 1, 0, 3),
                ],
                "origin",
            )["o"]["unclear"],
            2,
        )

    def test_invalid(self):
        for x in ([], [self.r(1, 0, 0)], [self.r(1, 0, 1, 3), self.r(1, 1, 0)]):
            with self.assertRaises(ValueError):
                summarize(x, "origin")

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            summarize([self.r(1, 0, 0), self.r(1, 0, 0), self.r(1, 1, 0)], "origin")

    def test_key(self):
        with self.assertRaises(ValueError):
            summarize([self.r(1, 0, 0), self.r(1, 1, 0)], "x")
