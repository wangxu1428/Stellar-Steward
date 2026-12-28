import unittest
import torch
from .cost55 import S, relocation, components, tradition_cost, witnessed
from .frozen55 import fingerprint


class Tests(unittest.TestCase):
    def test_hook_ambiguity(self):
        fee=torch.tensor(10000)
        cases=torch.tensor([[1,20000,2000],[2,20000,0],[2,20000,2000],[2,15000,1500]])
        e,_,ok=witnessed(fee,fee//10,torch.tensor(True),fee,torch.tensor(0),cases)
        self.assertEqual(ok.tolist(),[False,False,True,False])
        self.assertEqual(e.tolist(),[10000,10000,20000,10000])

    def test_migration(self):
        e,u,ok=relocation(*map(torch.tensor,([100]*5,[100,100,0,100,100],[1,1,1,1,2],
                                          [1,0,0,0,0],[-35,0,0,35,0],[0,1,0,0,0])))
        self.assertEqual(e.tolist(),[65*S,10*S,0,35*S,0])
        self.assertEqual(u.tolist(),[650000,0,0,350000,0])
        self.assertEqual(ok.sum().item(),3)

    def test_no_refund_by_disappearance(self):
        z=torch.zeros(1,2,2,33,dtype=torch.long)
        z[:,1,0,17]=500*S
        opening=torch.zeros(2,4,dtype=torch.long)
        flag=torch.zeros(1,1,2,dtype=torch.long)
        hires=torch.zeros(1,1,2,2,dtype=torch.long)
        self.assertEqual(components(z,opening,flag,hires,flag)[2].sum().item(),0)
        with self.assertRaises(ValueError):
            components(z,opening,flag,hires,flag+1)

    def test_trait_price(self):
        n=torch.tensor([0,0,0])
        cost=tradition_cost(n,torch.tensor([1,1,0]),torch.tensor([100,120,120]))
        self.assertEqual(cost.tolist(),[300*S,312*S,0])

    def test_reject_empty_cohort(self):
        with self.assertRaises(ArithmeticError):
            fingerprint(torch.zeros(1,1,1,2),torch.ones(1,1,1,2,dtype=torch.bool))
