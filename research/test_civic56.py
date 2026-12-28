"""Tests independent of the restricted observations."""
import unittest
import torch
from .civic56 import charges
from .joint54 import S


class Agenda(unittest.TestCase):
    def test_activations_use_opening_size(self):
        x=torch.zeros((3,20),dtype=torch.long)
        x[:,6]=torch.tensor([10,30,0])
        x[:,7]=53
        x[:,8]=54
        due,_=charges(x,x[:,0])
        self.assertEqual(due.tolist(),[53*S//10,159*S//10,0])

    def test_spy_network_fee_and_regime(self):
        x=torch.zeros((4,20),dtype=torch.long)
        x[:,11:13]=1
        x[:,13]=torch.tensor([0,5,10,0])
        _,paid=charges(x,torch.tensor([0,0,0,1]))
        self.assertEqual(paid.tolist(),[20*S,19*S,18*S,25*S])
        x[0,19]=1
        with self.assertRaises(ValueError):
            charges(x,x[:,0])
