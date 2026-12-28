import unittest
import numpy as np
from . import dynamic28 as d
from .priorities29 import Goal,compare
from .test_dynamic28 import FIT


class Weighting(unittest.TestCase):
    def test_real_tradeoff(self):
        delta={'alloys':8.99736,'minerals':-18.00942}
        self.assertFalse(compare(delta,dict(alloys=2,minerals=1))['prefer_change'])
        self.assertTrue(compare(delta,dict(alloys=4,minerals=1))['prefer_change'])
        self.assertFalse(compare(delta,dict(alloys=4,minerals=1),extra_cost=20)['prefer_change'])
        self.assertFalse(compare(delta,dict(alloys=4),violations=['player veto'])['prefer_change'])
        self.assertEqual(compare(delta,dict(alloys=4))['unpriced'],['minerals'])
        with self.assertRaises(ValueError):
            compare(delta,dict(unity=1))

    def test_soft_cost_and_clipping(self):
        s=d.prepare(FIT,2,720)[0]
        s=s._replace(alloy=s.reserve+np.array([0,10]),research=s.target+np.array([0,4]),
                     short=np.array([0,10]))
        self.assertEqual(d.score(s).tolist(),[True,False])
        self.assertEqual(Goal(1,0,0)(s).tolist(),[0,0])
        self.assertEqual(Goal(1,1,.2)(s).tolist(),[0,2])
        self.assertEqual(Goal(1,1,1)(s).tolist(),[0,-6])

    def test_goal_counterfactual(self):
        case=d.prepare(FIT,16,747,True)
        s,h=d.play(case,d.balance,True)
        ids=np.arange(16)
        for g in [Goal(1,0,1),Goal(0,1,0)]:
            q=d.counterfactual(case,h,5,ids,utility=g)
            np.testing.assert_array_equal(q[ids,h[5][1]],g(s))
