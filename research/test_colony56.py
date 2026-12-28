"""Incompatible branches must stay out of the cash ledger."""
import unittest
import torch
from .colony56 import assign
from .joint54 import S


class Colonies(unittest.TestCase):
    def calculate(self,rows):
        flags=torch.ones((1,len(rows),1),dtype=torch.bool)
        prior=torch.full((1,len(rows),1,11),40*S)
        return assign([[0,t,0,1,*v] for t,v in enumerate(rows)],flags,prior)

    def test_one_flag_and_two_events(self):
        entries=[[-1,0,1,1,2],[-1,0,1,1,3],[-1,0,0,1,4],[-1,0,0,1,2]]
        grants,stats=self.calculate(entries)
        self.assertEqual(grants.sum(-1).flatten().tolist(),[240*S,0,0,0])
        self.assertEqual(stats,dict(marker=0,hive=1,already_settled=2,unknown=1))

    def test_exhaustive_options_are_not_all_material(self):
        rows=[[i,7170+i,0,1,2] for i in range(8)]
        grants,stats=self.calculate(rows)
        self.assertEqual(stats['marker'],8)
        self.assertEqual(grants.sum((0,1,2)).tolist(),[240*S]*4+[0,0,0,240*S])
        self.assertEqual(grants[0,:,0,0].nonzero().flatten().tolist(),[5])
        self.assertEqual(grants[0,:,0,1].nonzero().flatten().tolist(),[6])

    def test_reject_old_or_conflicting_markers(self):
        for row in ([6,7169,0,1,2],[5,7201,0,1,2],[5,7200,0,1,3],[3,7182,1,1,2],
                    [0,7188,0,0,2],[8,7199,0,1,2],[-1,7190,0,1,2]):
            with self.assertRaises(ValueError):
                self.calculate([row])

    def test_distinct_empire_months_required(self):
        flags=torch.ones((1,1,1),dtype=torch.bool)
        prior=torch.ones((1,1,1,11),dtype=torch.long)
        for entries in ([],[[0,0,0,1,5,7178,0,1,2]]*2):
            with self.assertRaises(ValueError):
                assign(entries,flags,prior)
