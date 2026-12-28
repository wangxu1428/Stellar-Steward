"""Cross-check the closed form against independent per-lot accounting."""
import unittest
import torch
from .quotes56 import S,ALL_LOTS,walk,order,decay,fees,clear_volume
from .secondary56 import alternatives


def manual(level,lots):
    gross=0
    side=1 if lots>0 else -1
    for _ in range(abs(lots)):
        gross+=100*S+level
        step=2*S if level>0 or (level==0 and side>0) else 3*S//5
        level=min(max(level+side*step,-80*S),400*S)
    return gross,level


class Market(unittest.TestCase):
    def test_ladder(self):
        values=[-80*S,-75*S,-1000001,-60000,-1,0,1,2*S,75*S,399*S,400*S]
        sizes=[-200,-50,-17,-2,-1,0,1,2,10,15,50,200]
        x,n=torch.meshgrid(torch.tensor(values),torch.tensor(sizes),indexing='ij')
        actual=torch.stack(walk(x,n),-1)
        expected=torch.tensor([[manual(i,j) for j in sizes] for i in values])
        self.assertTrue(torch.equal(actual,expected))

    def test_zero_market(self):
        levels=torch.zeros(1,11,dtype=torch.long)
        quantity=torch.tensor([[-50,0,0,0,10,50,0,0,0,0,0]])
        delta,volume,_=order(levels,quantity,30)
        self.assertEqual(int(delta[0,4]),-1417*S)
        self.assertEqual(int(delta[0,5]),-9685*S)
        self.assertEqual(int(delta[0,0]),298550000)
        self.assertEqual(int(volume[0,0]),-5000*S)
        self.assertEqual(int(volume[0,5]),500*S)

    def test_round_trip_cannot_give_free_trade(self):
        for initial in (-80,-31,0,2,80,399):
            a=torch.full((1,11),initial*S)
            for sign in (1,-1):
                n=torch.full_like(a,sign*10)
                cash,v,after=order(a,n,30)
                back,w,_=order(after,-n,30)
                self.assertTrue((cash+back<0).all())
                self.assertTrue((v+w==0).all())

    def test_fractions_rejected(self):
        with self.assertRaises(ValueError):
            clear_volume(torch.zeros(1,5,dtype=torch.long),torch.ones(1,10,dtype=torch.long),30)

    def test_mean_reversion_and_commissions(self):
        x=torch.tensor([0,-S,S,-55*S,60*S])
        y=decay(x)
        self.assertTrue(torch.all(y.abs()<=x.abs()))
        self.assertTrue(torch.all(x*y>=0))
        self.assertEqual(fees(torch.tensor([13,24,7,16])).tolist(),[30,20])

    def test_discount_cap_and_combination(self):
        opening=torch.tensor([[34700*S,100*S]])
        awards=torch.tensor([[[1000,2000,0,0,0,0],[500,0,0,0,600,0]]])*S
        out=alternatives(awards,opening,torch.tensor([[35000,25000]])*S,torch.tensor([[-5000,0]])*S)
        self.assertEqual(out[0,0,10:12].tolist(),[300*S]*2)
        self.assertEqual(int(out[0,1,6]),1100*S)
        self.assertEqual(int(out[0,1,10:].sum()),0)
        self.assertTrue(torch.equal(out[...,:6],awards))
