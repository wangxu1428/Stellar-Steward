"""Institutional price scenarios and accounting consistency."""
import unittest
import torch
from .production56 import inputs,S
from .planning56 import init,preview,pay,progress
from .doctrine56 import rates
from .test_industrial56 import sample


class PublicCosts(unittest.TestCase):
    def test_serving_council_and_hive_stack(self):
        flags=torch.zeros((4,16),dtype=torch.long)
        flags[2:,6]=1
        flags[3,1]=1
        p=rates(flags,torch.tensor([0,1,1,1]))
        self.assertEqual(p.colonizer.tolist(),[100,60,35,10])
        self.assertEqual(p.hull.tolist(),[100,60,60,35])
        self.assertEqual((p.adjacent//S).tolist(),[75,75,75,37])

    def test_colony_receipt(self):
        seat=sample(True)
        seat.update(bonus=1,doctrine=[0,1,0,0,0,0,1]+[0]*9)
        b=inputs([seat])
        s,f=init(b,['full'])
        s.outposts.fill_(2)
        s.claim_start.fill_(2)
        preview(b,s,f)
        self.assertEqual(int(s.ship_need),20*S)
        self.assertEqual(s.colony_need.tolist(),[[50*S,0]])
        before=s.stock.clone()
        balance,bills=pay(b,s,f,before.clone())
        self.assertTrue(torch.equal(balance+bills.sum(1),before))
        self.assertEqual(bills[0,2].tolist(),[0,0,50*S,0,20*S,0,0,0])

    def test_energy_influence_and_distance_are_not_interchangeable(self):
        seat=sample()
        seat.update(doctrine=[1,0,1,1]+[0]*12)
        b=inputs([seat])
        s,f=init(b,['full'])
        s.elapsed=12
        _,bills=pay(b,s,f,s.stock.clone())
        self.assertEqual(bills[0,4,4:6].tolist(),[90*S,52*S])
        self.assertEqual(int(s.influence_spent),52*S)

    def test_malformed_traits_fail_closed(self):
        for v in ([0]*15,[0]*17,[4]+[0]*15,[0]*15+[2],[-1]*16):
            with self.assertRaises(ValueError):
                inputs([dict(sample(),doctrine=v)])

    def test_colonization_speed_starts_after_transit(self):
        seat=sample()
        seat.update(doctrine=[0]*15+[1])
        s,f=init(inputs([seat]),['full'])
        s.transit_wait.fill_(1)
        progress(s)
        self.assertEqual(int(s.develop_wait),20)
        self.assertEqual(int(s.colonies),0)
