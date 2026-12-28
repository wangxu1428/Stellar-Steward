import unittest
import numpy as np
from . import arena26 as a


class Arena(unittest.TestCase):
    def test_shortage_cannot_be_paid_off(self):
        out=np.zeros((21,4),dtype=np.int32)
        out[18]=[90,90,90,89]
        out[3]=[100,100,100,100]
        out[12]=[1,0,0,0]
        out[13]=[0,3,1,0]
        ok,cost,reward=a.grade(np,out,90,100)
        np.testing.assert_array_equal(ok,[False,True,True,False])
        self.assertGreater(reward[2],reward[1])
        self.assertGreater(reward[1],max(reward[0],reward[3]))

    def test_horizon_and_supply(self):
        x=a.scenarios(256,1947)
        self.assertEqual(a.features(x).shape,(256,24))
        plans=np.arange(256,dtype=np.int32)
        out=a.s.simulate(x[0],plans=plans)
        np.testing.assert_array_equal(out[4]+out[6:10].sum(0)+(out[16]>=0),x[0][4]+9)
        self.assertEqual(out[13:15,-1].sum(),0)
        with self.assertRaises(ValueError):
            a.s.simulate(x[0],plans=plans+1)
        with self.assertRaises(ValueError):
            a.s.simulate(x[0],plans=plans,months=100)

    def test_held_out_ranges(self):
        easy=a.scenarios(256,130)
        hard=a.scenarios(256,131,hard=True)
        self.assertLess(easy[0][10].max(),hard[0][10].min())
        self.assertGreater(easy[0][11].min(),hard[0][11].max())
