"""Small reference tests. Request CUDA explicitly with train16 --backend cuda."""
import unittest
import numpy as np

from research import train16 as t


class Training(unittest.TestCase):
    def test_disjoint_and_repeatable(self):
        a,b=t.synthetic()
        x,y=t.synthetic()
        np.testing.assert_array_equal(a,x)
        np.testing.assert_array_equal(b,y)
        self.assertFalse(np.array_equal(a,b))
        with self.assertRaises(ValueError):
            t.experiment(a,a.copy(),backend='cpu',iterations=1,batch=16,eval_count=32)

    def test_cpu_control_and_freeze(self):
        a,b=t.synthetic()
        report,policy=t.experiment(a,b,backend='cpu',iterations=2,batch=128,eval_count=512)
        self.assertFalse(policy.flags.writeable)
        self.assertEqual(report['training_cases'],256)
        self.assertEqual(report['evaluation_cases'],512)
        self.assertFalse(report['deployed'])
        self.assertEqual(report['backend'],'cpu')
        self.assertEqual(report['changes_from_spread'],0)
        self.assertEqual(report['evaluation']['spread']['rate'],report['evaluation']['learned']['rate'])

    def test_bounds(self):
        x,y=t.synthetic()
        for bad in [dict(iterations=0),dict(batch=0),dict(batch=10**7),dict(eval_count=0),
                    dict(backend='silent-fallback')]:
            with self.assertRaises(ValueError):
                t.experiment(x,y,**bad)
        for col,value in [(2,-1),(2,5001),(0,10000000)]:
            z=x.copy()
            z[0,col]=value
            with self.assertRaises(ValueError):
                t.experiment(z,y,backend='cpu')

    def test_frozen_safety_baseline(self):
        a,b=t.synthetic()
        policy=np.full(t.r.SIZE,-1,dtype=np.int64)
        report=t.evaluate(b,policy,450,256)
        self.assertEqual(report['safe_spread']['learned_only'],0)
        self.assertEqual(report['safe_spread']['baseline_only'],0)
        self.assertTrue((policy==-1).all())

    def test_paired_summary(self):
        x,y=t.synthetic()
        report,_=t.experiment(x,y,backend='cpu',iterations=2,batch=2048,eval_count=1024)
        good=report['evaluation']['learned']['successes']
        for comparison in report['evaluation'].values():
            self.assertEqual(comparison['successes']+comparison['learned_only']-
                             comparison['baseline_only'],good)
