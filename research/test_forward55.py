import unittest
import torch
from .forward55 import forecast,S


class ForwardTests(unittest.TestCase):
    def setUp(self):
        self.x=torch.zeros((11,27),dtype=torch.long)
        self.x[:,1]=300*S
        self.x[:,16:19]=torch.tensor([5000,500,500])
        self.payroll=torch.full((11,2),20*S,dtype=torch.long)

    def test_single_charge_and_lag(self):
        initial=self.x.clone()
        states=forecast(self.x,self.payroll,9)
        self.assertTrue(torch.equal(initial,self.x))
        self.assertEqual(states[1,0,0,1],0)
        self.assertEqual(states[1,6,0,21],0)
        self.assertEqual(states[1,7,0,21],1)
        self.assertEqual(states[1,8,0,20],1)
        self.assertEqual(states[0,8,0,1],300*S)

    def test_no_history_channel(self):
        with self.assertRaises(ValueError):
            forecast(self.x[None].expand(241,-1,-1),self.payroll)
        full=forecast(self.x,self.payroll,36)
        short=forecast(self.x,self.payroll,12)
        self.assertTrue(torch.equal(full[:,:12],short))

    def test_cash_limit(self):
        self.x[:,1]-=1
        self.assertEqual(forecast(self.x,self.payroll,12)[...,20].sum().item(),0)
