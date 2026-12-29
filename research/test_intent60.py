"""Unit tests for research.intent60."""

import unittest
from types import SimpleNamespace

import torch

from research.intent60 import DIM, apply, observe


class IntentTests(unittest.TestCase):
    def setup_case(self):
        n = 3
        b = SimpleNamespace(
            stock=torch.zeros(n, 8, dtype=torch.int64),
            net=torch.zeros(n, 11, dtype=torch.int64),
            valid=torch.ones(n, 8, dtype=torch.bool),
            population=torch.full((n,), 1000, dtype=torch.int64),
            pressure=torch.zeros(n),
            hive=torch.tensor([False, True, False]),
        )
        s = SimpleNamespace(
            stock=b.stock.clone(),
            net=b.net[:, :8].clone(),
            shares=torch.zeros(n, 8, dtype=torch.int64),
            urgency=torch.zeros(n, dtype=torch.int64),
            enabled=torch.tensor([[1] * 8, [1, 1, 1, 0, 1, 1, 1, 1], [1] * 8], dtype=torch.bool),
            jobs=torch.zeros(n, 10),
            research=torch.zeros(n, 3),
            tech_level=torch.zeros(n, 3),
            site_clock=torch.zeros(n, 6),
            ship_clock=torch.zeros(n, 6),
            population=b.population.clone(),
            stress=torch.zeros(n),
            elapsed=0,
            size=torch.ones(n) * 100,
            worlds=torch.ones(n),
        )
        for name in (
            "surface_start",
            "finished",
            "fleet_start",
            "ships",
            "colony_start",
            "colonies",
            "support_start",
            "support",
            "claim_start",
            "outposts",
        ):
            setattr(s, name, torch.zeros(n, dtype=torch.int64))
        f = SimpleNamespace(
            **{
                k: torch.zeros(n, dtype=torch.bool)
                for k in ("sites", "fleet", "frontier", "colonies", "support")
            }
        )
        return b, s, f

    def test_observe(self):
        b, s, _ = self.setup_case()
        x = observe(b, s, 60)
        self.assertEqual(tuple(x.shape), (3, DIM))
        self.assertEqual(x.dtype, torch.float32)
        self.assertTrue(torch.isfinite(x).all())
        x[0, 0] = 9
        self.assertEqual(int(b.stock[0, 0]), 0)

    def test_apply_is_repeatable_and_conserves_shares(self):
        b, s, f = self.setup_case()
        actions = torch.tensor([0, 2, 3], dtype=torch.int64)
        apply(b, s, f, actions)
        self.assertEqual(s.shares[0].tolist(), [92, 105, 100, 94, 78, 150, 49, 55])
        self.assertEqual(int(s.shares[1].sum()), 831)
        self.assertEqual(int(s.shares[2].sum()), 723)
        self.assertGreater(s.shares[2, 5].item(), 150)
        self.assertLessEqual(s.shares[2, 7].item(), 55)
        before = s.shares.clone()
        apply(b, s, f, actions)
        self.assertTrue(torch.equal(before, s.shares))

    def test_invalid_action_is_atomic(self):
        b, s, f = self.setup_case()
        before = s.shares.clone()
        with self.assertRaises(ValueError):
            apply(b, s, f, torch.tensor([0, 7, 1], dtype=torch.int64))
        self.assertTrue(torch.equal(before, s.shares))
