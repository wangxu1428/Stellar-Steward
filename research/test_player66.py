import unittest

from .player66 import BASE, choose, matched, outcome


class Verdict(unittest.TestCase):
    def test_fallback_is_not_a_win(self):
        rows = [dict(seed=30, arm=i, alive=i, gap=i, code=4, victor=-1) for i in (0, 1)]
        result = choose(rows, [BASE, [1] * 8])
        self.assertEqual(result["index"], 1)
        self.assertEqual(matched(rows)["wins"], 0)
        self.assertEqual(outcome(dict(victor=-1, code=6)), "tie")
        with self.assertRaises(ValueError):
            matched(rows + rows)

    def test_sole_victory_first(self):
        rows = [
            dict(seed=30, arm=i, alive=1, gap=1000 * i, code=5, victor=i)
            for i in (0, 1)
        ]
        self.assertEqual(choose(rows, [BASE, [1] * 8])["index"], 0)
        self.assertEqual(matched(rows)["loss"], 1)
