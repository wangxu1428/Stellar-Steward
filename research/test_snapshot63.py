import unittest

from research.snapshot63 import enemy_hull, ordinary_research, replay, section


class Archive(unittest.TestCase):
    def test_adjacent_growth(self):
        first = dict(
            run=0,
            country=4,
            path="cosmogenesis_path",
            month=10,
            playable=16,
            tech=8,
            obj=dict(research_tech=240),
        )
        last = dict(first, month=16, tech=10, obj=dict(research_tech=260))
        self.assertEqual(
            replay([first, last]), [dict(tech=2, actual=20, legacy=1600, predicted=20)]
        )
        for changes in [
            dict(run=1),
            dict(country=6),
            dict(tech=0),
            dict(month=10),
            dict(playable=6),
            dict(path="other"),
        ]:
            with self.assertRaises(ValueError):
                replay([first, dict(last, **changes)])

    def test_incomplete_snapshot(self):
        with self.assertRaises(ValueError):
            section(b"\nwar=\n{\n\t9=", b"war")

    def test_conversion(self):
        self.assertEqual(enemy_hull(604), 5)
        self.assertEqual(ordinary_research(8), 20)
        self.assertEqual(ordinary_research(16), 10)
        with self.assertRaises(ValueError):
            enemy_hull(0)
