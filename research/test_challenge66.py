import unittest
from types import SimpleNamespace as NS

import torch

from .challenge66 import Pursuit, territory
from .fronts65 import ordinary_wake
from .pressure66 import Neighbors, S, pick_payment, tier


class Cases(unittest.TestCase):
    def test_seven_seats(self):
        seats = territory(torch.arange(7)) + 4
        self.assertEqual(seats.sum(1).tolist(), [400] * 7)
        self.assertEqual(seats.sum(0).tolist(), [400] * 7)
        self.assertFalse(
            ordinary_wake(2400, torch.tensor([78000]), torch.tensor([105000]), 1)[
                1
            ].item()
        )
        self.assertTrue(
            ordinary_wake(2400, torch.tensor([78000]), torch.tensor([105000]), 2)[
                1
            ].item()
        )

    def test_bands(self):
        self.assertEqual(
            tier(
                torch.tensor([-1, 49, 50, 100, 101, 150, 151, 201, 250, 251]) * S
            ).tolist(),
            [0, 0, 1, 1, 2, 2, 3, 4, 4, 5],
        )

    def test_exact_one_fee(self):
        stock = torch.tensor(
            [
                [
                    [250, 200, 1200],
                    [90, 200, 110],
                    [400, 300, 50],
                    [300, 800, 100],
                    [1000, 500, 600],
                ]
            ]
        )
        net = stock * 0
        net[0, 0, 2] = -100
        price = stock[:, :, 0] * 0 + 250
        request = price > 0
        safe = torch.tensor([[False, False, True, False, True]])
        mode = torch.tensor([[0, 1, 0, 2, 1]])
        fee, raid = pick_payment(stock, net, request, price, safe, mode)
        self.assertEqual(fee[0, 0].tolist(), [250, 0, 0])
        self.assertEqual(raid.tolist(), [[False, True, True, True, False]])
        self.assertTrue((fee <= stock).all())
        self.assertTrue(((fee.sum(2) > 0) ^ raid).all())

    def test_no_early_tribute(self):
        Neighbors.levy(None, NS(turn=4), None, None)

    def test_pursuit(self):
        z = torch.zeros((1, 7), dtype=torch.long)
        p = NS(route=z + 3, stage=z + 2, hearts=z.clone(), peak=z + 4)
        g = NS(
            z=z, hazard=z[:, 0], n=7, turn=4, paths=p, noise=lambda *_: z[:, :, None]
        )
        q = Pursuit(g, torch.tensor([2]))
        live = z == 0
        self.assertTrue(q.alarm(g, live).all())
        p.stage.fill_(3)
        p.hearts.fill_(79999)
        q.resolve(g, live, ~live)
        self.assertFalse(q.spawn.any())
        p.hearts += 1
        q.resolve(g, live, ~live)
        first = q.spawn.clone()
        lost = q.strike(g, z + 10, z + 100, live)
        self.assertEqual(int(lost.sum()), 10)
        p.stage[0, 0] = 5
        g.turn += 1
        self.assertFalse(q.resolve(g, live, p.stage == 5).any())
        self.assertTrue(torch.equal(q.spawn, first))
        self.assertTrue(q.resolve(g, p.stage == 5, p.stage == 5)[0, 0])
        self.assertFalse(q.strike(g, z + 10, z + 100, live).any())
