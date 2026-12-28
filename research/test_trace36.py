import unittest

import numpy as np

from research import trace36 as tr


class ExactTest(unittest.TestCase):
    def setUp(self):
        self.fit = dict(gap=60, offers={"0": 2, "3": 3, "5": 2, "16": 2},
                        changes=9, war_span=[33], gross_use=40, alloy=25, science=130)

    def test_rules_legality_and_card_order(self):
        case = tr.sim.prepare(self.fit, 5, 360)
        for fn in (tr.sim.balance, tr.sim.forecast, tr.sim.reactive):
            seq = tr.rule_path(case,fn)
            self.assertEqual(seq.shape,(4,5))
        self.assertEqual(list(tr.choices([3,3,3])),[(1,2,0),(2,1,0)])
        self.assertEqual(list(tr.choices([0,16,17])),[(0,5,1)])

    def test_exhaustive_vs_scalar(self):
        case = tr.sim.prepare(self.fit,1,361)
        s,t,ts = case
        s=s._replace(reserve=s.alloy+240*s.forge+200,target=240*s.lab+220)
        t=t._replace(onset=np.array([999]),menus=np.array([[3],[1],[4],[0]]))
        case=(s,t,ts)
        paths=[]
        for cards in tr.choices(t.menus[:,0]):
            for j in range(16):
                p=np.array([2*x+((j>>i)&1) for i,x in enumerate(cards)])
                if tr.sim.score(tr.e.replay(case,p[:,None]))[0]:
                    paths.append(p)
        self.assertTrue(paths)
        base=tr.rule_path(case)[:,0]
        r=tr.exact(case,paths[0],base)
        self.assertEqual(r["paths"],32)
        self.assertEqual(r["passing"],len(paths))
        self.assertEqual(r["nearest_rule"],min(sum(p!=base) for p in paths))

    def test_legality(self):
        case = tr.sim.prepare(self.fit,2,362)
        with self.assertRaises(ValueError):
            tr.e.replay(case,np.full((4,2),12))
