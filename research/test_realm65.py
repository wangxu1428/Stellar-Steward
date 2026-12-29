"""Synthetic gate tests. Never require the game or private opening files."""

import unittest
from types import SimpleNamespace as NS

import torch

from .discovery65 import Science, effect
from .fronts65 import Fronts, ordinary_wake, response
from .production56 import S
from .realm65 import Finale, allocation, virtual_bonus
from .society65 import Works, plan, schedule


class Rules(unittest.TestCase):
    def test_prior_partners_only(self):
        fleet = torch.tensor([[4, 10, 20], [0, 10, 20]])
        pact = torch.zeros((2, 3, 3), dtype=torch.bool)
        pact[0, 0, 1] = True
        result = response(
            fleet, torch.tensor([1, 2]), pact, torch.tensor([True, False])
        )
        self.assertEqual(result.tolist(), [[4, 10, 0], [0, 10, 20]])
        self.assertEqual(int((fleet - result).sum()), 20)

    def test_sleepers(self):
        peak = torch.tensor([70000, 70001, 120000, 120001, 220000])
        draws = torch.tensor([1, 1, 180000, 180000, 1000000])
        self.assertFalse(ordinary_wake(2395, peak, draws)[0].any())
        gate, wake = ordinary_wake(2400, peak, draws)
        self.assertEqual(gate.tolist(), [False, True, True, True, True])
        self.assertEqual(wake.tolist(), [False, True, False, True, False])

    def test_virtual_and_modifiers(self):
        self.assertEqual(
            virtual_bonus(torch.tensor([1, 7, 8])).tolist(), [650, 50, -50]
        )
        x = effect(
            {
                "planet_technician_energy_produces_mult": 0.05,
                "stations_produces_mult": 0.10,
                "worker_and_simple_drone_cat_bonus_workforce_mult": 0.05,
            }
        )
        self.assertEqual([x[i] for i in (12, 16, 19, 20)], [50, 50, 100, 100])

    def test_balanced_assignment(self):
        seats = torch.arange(16)
        for start in (9000, 9032, 9064):
            flags = allocation(torch.arange(start, start + 32), seats)
            self.assertTrue((flags.sum(1) == 8).all())
            self.assertTrue((flags[:16] != flags[16:]).all())

    def test_finish_awarded_once(self):
        names = ["a", "b", "c", "d", "e", "f", "z"]
        data = dict(branches=dict(a=names), nodes={k: dict(deps=[]) for k in names})
        data["nodes"]["b"]["deps"] = ["f"]
        result = schedule(data, "a")
        self.assertEqual(result[-1], ["b", "z"])
        self.assertEqual(len(result), 6)
        for machine in (True, False):
            for objective in range(4):
                tree = plan(data, objective, objective, 3, False, machine, 0)
                self.assertEqual(len(set(tree)), 7)
                self.assertEqual(tree[3], "virtuality" if machine else "synthetics")

    def test_and_or_and_tier(self):
        x = Science.__new__(Science)
        x.mask = torch.tensor(
            [
                [False, False, True, False],
                [False, True, False, True],
                [False, True, True, False],
            ]
        )
        x.count = torch.tensor([[9], [9], [5]])
        x.previous = torch.zeros(4, dtype=torch.long)
        x.threshold = torch.tensor([6, 0, 0, 0])
        x.require = [
            (torch.tensor([0]), [torch.tensor([1])]),
            (torch.tensor([0]), [torch.tensor([2]), torch.tensor([3])]),
        ]
        self.assertEqual(x.valid()[:, 0].tolist(), [False, True, False])
        x.count[2, 0] += 1
        self.assertTrue(x.valid()[2, 0])

    def test_rich_but_unqualified(self):
        def project(i):
            stage = dict(
                months=120, cost=dict(alloys=5000), flow=dict(energy=100), mod={}
            )
            return dict(stages=[stage, stage])

        bank = dict(mega={str(i): project(i) for i in range(7)})
        z = torch.zeros((1, 3), dtype=torch.long)
        stock = torch.full((3, 8), 100000 * S)
        g = NS(z=z, turn=2, e=NS(s=NS(stock=stock)), error=z.new_zeros(()))
        w = Works(g, bank)
        science = NS(key=torch.arange(8), mask=torch.zeros((3, 8), dtype=torch.bool))
        science.mask[[0, 2], 0] = True
        science.mask[[1, 2], 3] = True
        live = torch.ones(3, dtype=torch.bool)
        w.begin(g, science, live, z.flatten(), ~live)
        self.assertEqual(w.paid[:, 4].tolist(), [0, 0, 5000 * S])
        w.settle(live)
        self.assertFalse(w.flow.any())
        w.settle(live)
        self.assertEqual(w.flow[:, 0].tolist(), [0, 0, 100 * S])
        science.wonders = torch.tensor([False, True, True])
        science.mask[:, 1] = True
        wonder = Works(g, bank)
        wonder.begin(g, science, live, z.flatten(), ~live, wonder=True)
        self.assertEqual(wonder.paid[:, 4].tolist(), [0, 0, 5000 * S])

    def test_split_deployments(self):
        z = torch.zeros((1, 16), dtype=torch.long)
        c = NS(arrival=z[:, 0], broken=z[:, 0].clone())
        g = NS(
            hazard=z[:, 0],
            turn=1,
            scale=z[:, 0] + 1,
            n=16,
            result=z[:, 0],
            noise=lambda *a: z[:, :, None],
            error=z.new_zeros(()),
        )
        front = Fronts(g, c, True)
        front.hp.fill_(100000)
        front.stage.fill_(1)
        g.hazard = front.hp.sum(1)
        lost, taken, aid = front.battle(g, z + 11, z + 100, z + 2, z + 50)
        self.assertTrue((lost == 5).all())
        self.assertEqual(int(taken.sum()), 3)
        self.assertFalse(g.error)
        self.assertEqual(int(aid.sum()), 8000)

    def test_finale_size_and_approach(self):
        z = torch.zeros((1, 3), dtype=torch.long)
        f = Finale(z)
        f.size = torch.tensor([[100, 1000, 1000]])
        f.digest = torch.tensor([[False, False, True]])
        f.grow(z == 0)
        self.assertEqual(f.hearts.tolist(), [[60000, 6000, 18000]])
