import unittest
from . import drift53, panels53


class Diagnostics(unittest.TestCase):
    def setUp(self):
        self.data=dict(resources=['test'],traces=[[[[100000*i,100000,100000,0,100000,[]]]
                                               for i in range(13)]])

    def test_integer_clamping(self):
        self.assertEqual(drift53.settle(50,[-51,2],3),5)
        self.assertEqual(drift53.settle(50,[2,-51],3),4)
        self.assertEqual(drift53.settle(1,[1],-4),0)

    def test_unknown_pulse_not_used(self):
        self.data['traces'][0][5][0][4]=12345678
        self.assertEqual(drift53.audit(self.data,False)['groups']['all']['miss'],1)
        self.assertEqual(panels53.horizons(self.data)[12]['miss'],0)
        self.data['traces'][0][0][0][4]=0
        self.assertEqual(panels53.horizons(self.data)[12]['zero_flips'],1)

    def test_reject_malformed_and_reconciliation_loss(self):
        self.data['traces'][0][7][0][0]+=1
        with self.assertRaises(ArithmeticError):
            panels53.horizons(self.data)
        self.data['resources'].append('test')
        with self.assertRaises(ValueError):
            drift53.audit(self.data,False)

    def test_two_same_month_interventions(self):
        first=self.data['traces'][0][0][0]
        first[0]=20000000
        edits=self.data['traces'][0][1][0][5]
        edits.extend([-1000000000,50000000])
        for frame in self.data['traces'][0][1:]:
            frame[0][0]+=50000000
        self.assertEqual(panels53.horizons(self.data)[12]['miss'],0)
        edits.reverse()
        with self.assertRaises(ArithmeticError):
            panels53.horizons(self.data)
