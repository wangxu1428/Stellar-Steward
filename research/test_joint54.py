import unittest
import torch
from .joint54 import S, acts, carry, quote_check
from .opening54 import forecast
from .lots54 import infer


class JointTests(unittest.TestCase):
    def test_recurrence_and_cap(self):
        d=torch.zeros((2,1,12,1,8),dtype=torch.long)
        d[1,:,0,:,5]=1010*S
        d[1,:,1,:,5]=-10*S
        d[0,:,0,:,1]=-7
        d[0,:,1,:,1]=5
        out=carry(torch.zeros((1,1,8),dtype=torch.long),d)
        self.assertEqual(out[12][1,0,0,5],990*S)
        self.assertEqual(out[12][0,0,0,1],5)

    def test_missing_quote(self):
        x=torch.zeros((1,2,1,10),dtype=torch.long)
        x[0,1,0,4]=25*S
        p=torch.full_like(x,-1)
        physical,known=acts(x,p)
        self.assertFalse(known.item())
        self.assertEqual(physical[0,0,0,4],25*S)
        self.assertEqual(physical[0,0,0,6],0)
        self.assertEqual(quote_check(x,p)['flagged'],0)
        p[0,0,0,4]=6*S
        self.assertEqual(acts(x,p)[0][0,0,0,6],-150*S)

    def test_ambiguous_and_negative(self):
        def qty(cost):
            return infer(*map(torch.tensor,[cost*S,S,S,100])).item()
        self.assertEqual(qty(-500),-500)
        self.assertEqual(qty(10000),0)

    def test_gaps_and_resumption(self):
        x=torch.zeros((1,1,1,27,4),dtype=torch.long)
        x[...,8,:]=torch.arange(4)
        self.assertEqual(forecast(x)['trend'][...,0].item(),4)
        x[...,16,0]=-1
        f=forecast(x)
        self.assertFalse(f['known'].item())
        self.assertEqual(f['linked'][...,0].item(),3)
        x[...,16,0]=0
        x[...,24,-1]=1
        x[...,17,-1]=100
        self.assertTrue(forecast(x)['joint_risk'].item())
