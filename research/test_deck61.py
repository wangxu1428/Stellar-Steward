"""Counterexample checks for draw."""

import unittest

try:
    import torch

    from research.deck61 import draw
except ImportError:
    torch = None


@unittest.skipIf(torch is None, "torch unavailable; AST validation still runs")
class DrawTests(unittest.TestCase):
    def test_preference_and_distinctness(self):
        known = torch.zeros((1, 1, 12), dtype=torch.bool)
        cards, choice = draw(
            known,
            torch.tensor([[2]]),
            torch.ones(12, dtype=torch.int64),
            torch.full((1, 1, 12), 500_000, dtype=torch.int64),
        )
        offered = cards[0, 0]
        self.assertEqual(int(choice.item()), 2)
        self.assertEqual(torch.unique(offered).numel(), 3)
        self.assertEqual(offered.tolist(), [0, 1, 2])

    def test_locked_layer_stays_unavailable(self):
        known = torch.zeros((1, 1, 12), dtype=torch.bool)
        known[..., 0] = True
        noise = torch.full((1, 1, 12), 900_000, dtype=torch.int64)
        noise[..., 1] = 1
        noise[..., 5] = 2
        noise[..., 9] = 3
        cards, _ = draw(
            known, torch.tensor([[1]]), torch.ones(12, dtype=torch.int64), noise
        )
        self.assertFalse(bool((cards == 5).any() or (cards == 9).any()))

    def test_empty_offer_and_input_unchanged(self):
        known = torch.ones((1, 3, 12), dtype=torch.bool)
        before = known.clone()
        cards, choice = draw(
            known,
            torch.zeros((1, 3), dtype=torch.int64),
            torch.ones(12, dtype=torch.int64),
            torch.ones((1, 3, 12), dtype=torch.int64),
        )
        self.assertTrue(torch.equal(known, before))
        self.assertTrue(torch.equal(cards, torch.full_like(cards, -1)))
        self.assertTrue(torch.equal(choice, torch.full_like(choice, -1)))

    def test_weights_change_deterministic_winner(self):
        known = torch.ones((1, 1, 12), dtype=torch.bool)
        known[..., 0] = False
        known[..., 1] = False
        noise = torch.full((1, 1, 12), 900_000, dtype=torch.int64)
        noise[..., 0] = 800_000
        noise[..., 1] = 700_000
        first, _ = draw(
            known, torch.tensor([[3]]), torch.ones(12, dtype=torch.int64), noise
        )
        weights = torch.ones(12, dtype=torch.int64)
        weights[0] = 100
        second, _ = draw(known, torch.tensor([[3]]), weights, noise)
        self.assertFalse(torch.equal(first[..., 0], second[..., 0]))


if __name__ == "__main__":
    unittest.main()
