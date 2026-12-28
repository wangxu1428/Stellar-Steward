import unittest
from . import gap25


class Gap(unittest.TestCase):
    def test_observed_alloy_and_locality(self):
        def colony(pid,civ):
            return dict(planet_id=pid,civilian=civ,reported_civilian=civ,
                        by_kind={'miner':{'vacancy_upper':100}})
        row=dict(jobs=dict(planets=[colony(3,100),colony(6,400)]),
                 net={'alloys':17},stock={},investment={'empire_size':132})
        x=gap25.opening(row)
        self.assertEqual(x[4:6],[4,48])
        self.assertEqual(x[-1],17)
        self.assertEqual(x[10],132)

    def test_reject_short_run(self):
        with self.assertRaises(ValueError):
            gap25.evaluate({'months':[]},0)
