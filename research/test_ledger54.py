import unittest
import torch
from .ledger54 import S, audit, bound, direction, evidence


class LedgerTests(unittest.TestCase):
    def test_floor_and_cap_separate(self):
        x=torch.tensor([[-7,1010,1100]])
        self.assertEqual(bound(x,['food','influence','trade']).tolist(),[[0,1010,1100]])
        p=dict(year=2250,seat=0,events=[],prices=[{},{}],
               values=[[0]*4+[2*S,5*S,-4*S],[S*3]*4+[1000*S,1000*S,3*S]])
        data=dict(keys=['food','influence'],panels=[p],
                  cases=[[0,2250,'food',5*S,3*S],[0,2250,'influence',-3*S,-3*S]])
        r=audit(data,'cpu')
        self.assertEqual(r['cases'][0]['raw_gap'],7)
        self.assertEqual(r['after']['over_one'],1)
        data['cases'].pop()
        with self.assertRaises(ValueError):
            audit(data,'cpu')

    def test_mixed_move_and_trade(self):
        p=dict(prices=[{'energy':[S,S]},{'energy':[S//2,S//2]}],
               values=[[0]*4+[9*S],[0]*4+[3*S]],events=[['d','move',4*S,290000,0,0]])
        r=evidence(p,['energy','unity'],'energy',-5*S)
        self.assertEqual((r['group'],r['remainder']),('move_and_quote',-4))
        p['events'][0][3]=3*S
        self.assertEqual(evidence(p,['energy','unity'],'energy',-5*S)['paired_energy'],0)
        self.assertEqual(direction([2*S,2*S],[S,S],1),0)
        self.assertEqual(direction(None,[S,S],1),0)
