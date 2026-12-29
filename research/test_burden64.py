import unittest
from types import SimpleNamespace as NS

import torch

from research.burden64 import Navy
from research.industrial56 import S


class Burden(unittest.TestCase):
    def test_threshold_and_cancelled_excess(self):
        cap = torch.tensor([50, 50, 50])
        n = Navy(cap, cap * 3, cap * 2)
        b = NS(naval=cap * 0 + 15, military=cap * 0 + 3, cost=cap * 2)
        s = NS(
            stock=torch.zeros(3, 8, dtype=torch.long),
            ships=torch.tensor([7, 12, 17]),
            ship_work=torch.zeros(3, 2, dtype=torch.long),
        )
        s.naval_gain = s.ships * 5
        before = n.extra(b, s, cap == 0)
        self.assertEqual(
            before[:, 0].tolist(), [0, 15 * 1050 * 100 // 2, 20 * 1050 * 100]
        )
        self.assertTrue((before[:, [1, 2, 3, 5, 7]] == 0).all())
        self.assertEqual(n.request(b, s, cap == 0).tolist(), [True, False, False])
        self.assertFalse(n.extra(b, s, cap > 0).any())
        s.ship_work[:, 0] = 1
        self.assertTrue(torch.equal(before, n.extra(b, s, cap == 0)))
        s.naval_gain.fill_(35)
        s.ships.fill_(7)
        self.assertFalse(n.extra(b, s, cap == 0).any())

    def test_no_double_tax_on_yard(self):
        cap = torch.tensor([50])
        n = Navy(cap, cap * 0, cap * 2)
        b = NS(naval=cap * 0, military=cap * 0, cost=cap * 2)
        stock = torch.zeros(1, 8, dtype=torch.long)
        bill = stock.clone()
        bill[:, 2] = 3 * S
        s = NS(
            stock=stock,
            ships=cap * 0 + 1,
            naval_gain=cap * 2,
            yard=NS(special=cap * 0 + 1, bill=bill),
        )
        self.assertTrue(torch.equal(n.extra(b, s, cap == 0), bill))
