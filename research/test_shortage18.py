import unittest

from lab.economy18 import WEIGHTS
from research import shortage18,industry18


class SupplyTest(unittest.TestCase):
    def test_peak_not_sum(self):
        self.assertEqual(shortage18.delivery([-6,4,-6,10,-9],2),6)
        self.assertEqual(shortage18.delivery([1,2,3],0),0)

    def test_determinism(self):
        job=(18715,200,WEIGHTS)
        a=shortage18.check(job)
        self.assertEqual(a,shortage18.check(job))
        self.assertTrue(0<a['disagree']<200)
        self.assertEqual(a['count'],200)

    def test_fit_and_fresh_holdout(self):
        import numpy
        r=industry18.train(numpy,4096,9900)
        self.assertEqual(len(r['weights']),10)
        self.assertTrue(0<r['taken']<r['holdout'])
        self.assertGreater(r['agreement'],.90)
