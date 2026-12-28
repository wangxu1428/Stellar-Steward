"""Evidence attribution must work independently of observed stock residuals."""
import unittest
import torch
from .grants56 import choices,scoped
from .joint54 import S


class Grants(unittest.TestCase):
    def test_no_double_grant_when_counter_persists(self):
        x=torch.zeros((1,4,1,42),dtype=torch.long)
        x[0,1:,0,4]=1
        x[0,3:,0,4]=2
        x[0,0,0,32]=60*S
        x[0,2,0,32]=200*S
        count,credit=choices(x)[:2]
        self.assertEqual(credit[0,:,0,1].tolist(),[360*S,0,1000*S])
        self.assertEqual(int(count.sum()),2)
        self.assertEqual(int(credit[0,:,0,0].sum()),0)

    def test_mixed_tiers(self):
        x=torch.zeros((1,2,1,42),dtype=torch.long)
        x[0,1,0,:4]=torch.tensor([1,0,2,0])
        x[0,0,0,31]=100*S
        x[0,1,0,31]=1000*S
        self.assertEqual(int(choices(x)[1][0,0,0,0]),4200*S)

    def test_counter_reset_is_not_a_debit(self):
        x=torch.zeros((1,2,1,42),dtype=torch.long)
        x[0,0,0,1]=1
        with self.assertRaises(ValueError):
            choices(x)

    def test_mark_only_synchronous_payment(self):
        x=torch.zeros((1,3,4,42),dtype=torch.long)
        x[0,1:,:,20]=981
        x[0,1:,:,23]=1
        x[0,1:,:2,21]=1
        x[0,1:,1:3,22]=1
        x[0,:,:,31]=130*S
        fee=choices(x)[2]
        self.assertEqual(fee[0,0].tolist(),[600*S,0,0,0])
        self.assertFalse(fee[0,1].any())

    def test_pre_sale_storage_limit(self):
        stock=torch.tensor([40*S,120*S])
        limit=torch.tensor([100*S,100*S])
        self.assertEqual(scoped(torch.tensor([99*S,99*S]),stock,limit).tolist(),[60*S,0])
