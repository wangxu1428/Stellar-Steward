"""Cross-account receipts are non-interchangeable, including at a month's end."""
import unittest
import torch
from .joint54 import S
from .returns56 import evidence


class SecondaryReceipts(unittest.TestCase):
    def test_both_event_markers_required(self):
        records=torch.zeros((3,16),dtype=torch.long)
        records[0,13:]=torch.tensor([1,1,30])
        records[1,13]=1
        award,refund,charge=evidence(records)
        self.assertEqual(award[0].tolist(),[0,500*S,-500*S,0,0,0,0,0])
        self.assertFalse(award[1:].any())
        self.assertFalse(refund.any())
        self.assertFalse(charge.any())
        for row in ([0,1,30],[1,1,31],[1,0,15],[1,1,0]):
            records[1,13:]=torch.tensor(row)
            with self.assertRaises(ValueError):
                evidence(records)

    def test_no_refund_for_loss_or_completion(self):
        rows=torch.zeros((3,16),dtype=torch.long)
        rows[:,:2]=torch.tensor([95*S,63*S])
        rows[0,10]=1
        rows[1,9]=1
        rows[2,2:4]=torch.tensor([95*S,63*S])
        rows[2,7]=1
        rows[2,11:13]=torch.tensor([500*S,1144*S//10])
        _,claims,other=evidence(rows)
        self.assertFalse(claims[:2].any())
        self.assertEqual(claims[2].tolist(),[0,0,0,0,95*S,63*S,0,0])
        self.assertEqual(other[2].tolist(),[0,0,500*S,0,1144*S//10,0,0,0])
