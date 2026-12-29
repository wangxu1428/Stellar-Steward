"""Counterexample tests for pact formation, breach cooldown, and safety."""

import unittest

try:
    import torch

    from research.pact61 import treaties
except ImportError:
    torch = None
    treaties = None


@unittest.skipIf(
    torch is None, "torch unavailable; AST validation is performed by the caller"
)
class TreatyCounterexamples(unittest.TestCase):
    def base(self, trust=0):
        alive = torch.ones((1, 3), dtype=torch.bool)
        offer = torch.zeros((1, 3, 3), dtype=torch.bool)
        hostile = torch.zeros_like(offer)
        pact = torch.zeros_like(offer)
        scores = torch.full((1, 3, 3), trust, dtype=torch.int64)
        threat = torch.zeros((1,), dtype=torch.bool)
        return alive, offer, hostile, scores, pact, threat

    def test_one_sided_offer_does_not_form_pact(self):
        a, o, h, t, p, c = self.base(59)
        o[0, 0, 1] = True
        nt, np, attack = treaties(a, o, h, t, p, c)
        self.assertFalse(np[0, 0, 1].item())
        self.assertEqual(nt[0, 0, 1].item(), 59)

    def test_breach_clears_pact_and_blocks_attack_this_round(self):
        a, o, h, t, p, c = self.base(70)
        p[0, 0, 1] = p[0, 1, 0] = True
        o[0, 0, 1] = o[0, 1, 0] = True
        h[0, 1, 0] = True
        _, np, attack = treaties(a, o, h, t, p, c)
        self.assertFalse(np[0, 0, 1].item())
        self.assertFalse(attack[0, 0, 1].item())

    def test_dead_self_and_ally_are_not_attack_targets(self):
        a, o, h, t, p, c = self.base(80)
        a[0, 2] = False
        o[0, 0, 1] = o[0, 1, 0] = True
        p[0, 0, 1] = p[0, 1, 0] = True
        _, np, attack = treaties(a, o, h, t, p, c)
        self.assertFalse(attack[0, 0, 0].item())
        self.assertFalse(attack[0, 0, 1].item())
        self.assertFalse(attack[0, 0, 2].item())
        self.assertFalse(np[0, 0, 0].item())

    def test_crisis_accelerates_mutual_offer(self):
        a, o, h, t, p, c = self.base(40)
        o[0, 0, 1] = o[0, 1, 0] = True
        c[0] = True
        _, np, _ = treaties(a, o, h, t, p, c)
        self.assertTrue(np[0, 0, 1].item())


if __name__ == "__main__":
    unittest.main()
