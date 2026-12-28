import unittest
import numpy as np
from . import sandbox25 as s


class RolloutTests(unittest.TestCase):
    def test_conservation_and_partition(self):
        x=s.sample(101,872)
        for policy in (0,1,2):
            result=s.simulate(x,120,policy)
            np.testing.assert_array_equal(result[:,5:17],s.simulate(x[:,5:17],120,policy))
            np.testing.assert_array_equal(x[4],result[4]+result[6:10].sum(axis=0)+(result[16]>=0))
            np.testing.assert_array_equal(x[4],result[4]+result[13:16].sum(axis=0))
            self.assertTrue((result[:6]>=0).all())

    def test_construction_cost_and_first_output(self):
        x=np.array([[650,100,0,500,1,0,10,5,2,15,100,250,0,4]],np.int32).T
        t=[]
        s.simulate(x,240,trace=t)
        self.assertEqual(t[0][0],2)
        self.assertEqual(t[0][1][:2],[260,105])
        self.assertEqual(t[11][1][6],0)
        self.assertEqual(t[11][1][1],160)
        self.assertEqual(t[12][1][6],1)
        self.assertEqual(t[12][1][1],163)
        self.assertEqual(t[12][1][18],12*15+19)
        self.assertEqual(s.simulate(x,24)[13,0],0)

    def test_cross_arrives_after_two_months(self):
        x=np.array([[100,250,0,500,1,2,10,5,2,15,100,250,0,4]],np.int32).T
        t=[]
        s.simulate(x,60,trace=t)
        self.assertEqual(t[0][0],1)
        self.assertEqual(t[0][1][1],105)
        self.assertEqual(t[1][1][6],0)
        self.assertEqual(t[2][1][6],1)
        self.assertEqual(t[-1][1][14],1)

    def test_missing_data(self):
        with self.assertRaises(ValueError):
            s.simulate(s.sample(2).astype(float))
        with self.assertRaises(ValueError):
            s.simulate(s.sample(3),241)
