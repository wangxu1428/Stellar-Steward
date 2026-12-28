import unittest

import numpy as np

from research import sprint36 as s
from research import iterate36 as it


class SprintTests(unittest.TestCase):
    def test_priorities(self):
        # Faster on the primary case cannot buy a regression on a passed check.
        x = np.array([[[235,235,235],[237,237,241]],
                      [[190,190,232],[241,238,241]],
                      [[234,235,234],[237,237,240]]])
        np.testing.assert_array_equal(s.choose(x), [2,0,2])
        with self.assertRaises(ValueError):
            s.choose(np.zeros_like(x))

    def test_jobs_only(self):
        path = np.array([[0,7],[9,0],[3,9]])
        count=0
        for trial in s.swap_paths(path):
            count+=1
            np.testing.assert_array_equal(path//2,trial//2)
            np.testing.assert_array_equal((path%2).sum(0),(trial%2).sum(0))
        self.assertEqual(count,4)

    def test_retrieval_controls(self):
        fit=dict(offers={"0":1},changes=1,gap=22,gross_use=45,war_span=[35],alloy=29,science=125)
        case=s.sim.prepare(fit,20,12345)
        base=s.rule_path(case)
        view=s.sim.see(case[0],case[1],0,0)
        inp=s.e.observe(view)[0]
        a=int(base[0,0])
        pair=dict(window=0,observation=inp,preferred="BA" if a==0 else "AB",
                  reference="AB" if a==0 else "BA")
        bank=it.library([pair])
        self.assertIn(0,it.rollout(case,bank,{})[1])
        self.assertNotIn(0,it.rollout(case,bank,{(0,a):it.encode([inp])})[1])
        with self.assertRaises(ValueError):
            it.library([dict(pair,preferred="KL")])
        with self.assertRaises(ValueError):
            it.experiment({"fit":fit},[dict(pair,seed=94000200)])
