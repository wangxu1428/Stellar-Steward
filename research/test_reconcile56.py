import unittest
import torch
from .reconcile56 import ownership,candidates,match,S


class ScopeTests(unittest.TestCase):
    def test_reassign_occupied_colony(self):
        z=torch.zeros((1,2,2,33),dtype=torch.long)
        z[0,1,0,24]=33
        z[0,1,1,25]=33
        scope=torch.zeros((1,1,2,9),dtype=torch.long)
        scope[0,0,0,:2]=33
        settled=torch.zeros((1,1,2,5),dtype=torch.long)
        settled[0,0,0,0]=34
        self.assertEqual(ownership(z,scope,settled,False)[0,1,:,24:26].tolist(),[[33,33],[0,0]])
        self.assertEqual(ownership(z,scope,settled,True)[0,1,:,24:26].tolist(),[[34,34],[0,0]])
        self.assertEqual(z[0,1,:,24:26].tolist(),[[33,0],[0,33]])

    def test_negative_pre_reward_ledger(self):
        scope=torch.zeros((1,9),dtype=torch.long)
        settled=torch.zeros((1,5),dtype=torch.long)
        evidence=torch.zeros((1,12),dtype=torch.long)
        rates=torch.tensor([[0,11038400]])
        scope[0,6]=1
        offer=candidates(scope,settled,evidence,rates)
        # Before the award the interim unbounded ledger is negative.
        cash=torch.tensor([[0,30128000-(-36072000)]])
        self.assertEqual(int(match(cash,offer).sum()),1)
        self.assertFalse(match(torch.tensor([[0,30128000]]),offer).any())
        scope[0,6]=0
        self.assertFalse(match(cash,candidates(scope,settled,evidence,rates)).any())

    def test_choice_is_not_observed(self):
        scope=torch.zeros((1,9),dtype=torch.long)
        paid=torch.zeros((1,5),dtype=torch.long)
        e=torch.zeros((1,12),dtype=torch.long)
        e[0,6:8]=1
        e[0,8]=200*S
        options=candidates(scope,paid,e,scope[...,7:9])
        self.assertFalse(match(torch.zeros((1,2)),options).any())
        self.assertEqual(int(options[0,0,-1]),-600*S)
