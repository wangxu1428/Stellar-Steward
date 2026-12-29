"""Examples and counterexamples for research.battle61.fight."""

import unittest

import torch

from research.battle61 import fight


class FightTests(unittest.TestCase):
    def setUp(self):
        self.fleet = torch.tensor([[5, 2, 0]], dtype=torch.int64)
        self.power = torch.full((1, 3), 200, dtype=torch.int64)
        self.land = torch.tensor([[2, 1, 0]], dtype=torch.int64)
        self.pact = torch.zeros((1, 3, 3), dtype=torch.bool)
        self.attacks = torch.zeros((1, 3, 3), dtype=torch.bool)

    def test_overwhelming_attack_captures_last_system(self):
        self.attacks[0, 0, 1] = True
        loss, delta = fight(self.fleet, self.power, self.land, self.attacks, self.pact)
        self.assertEqual(delta.tolist(), [[1, -1, 0]])
        self.assertTrue(torch.all(loss >= 0))
        self.assertTrue(torch.all(loss <= self.fleet))

    def test_dead_attacker_cannot_capture(self):
        self.attacks[0, 2, 1] = True
        _, delta = fight(self.fleet, self.power, self.land, self.attacks, self.pact)
        self.assertEqual(delta.tolist(), [[0, 0, 0]])

    def test_self_attack_is_ignored(self):
        self.attacks[0, 0, 0] = True
        _, delta = fight(self.fleet, self.power, self.land, self.attacks, self.pact)
        self.assertEqual(delta.tolist(), [[0, 0, 0]])

    def test_allied_attack_is_ignored(self):
        self.pact[0, 0, 1] = self.pact[0, 1, 0] = True
        self.attacks[0, 0, 1] = True
        _, delta = fight(self.fleet, self.power, self.land, self.attacks, self.pact)
        self.assertEqual(delta.tolist(), [[0, 0, 0]])

    def test_input_tensors_are_not_modified(self):
        fleet, power, land = self.fleet.clone(), self.power.clone(), self.land.clone()
        attacks, pact = self.attacks.clone(), self.pact.clone()
        fight(self.fleet, self.power, self.land, self.attacks, self.pact)
        self.assertTrue(torch.equal(fleet, self.fleet))
        self.assertTrue(torch.equal(power, self.power))
        self.assertTrue(torch.equal(land, self.land))
        self.assertTrue(torch.equal(attacks, self.attacks))
        self.assertTrue(torch.equal(pact, self.pact))


if __name__ == "__main__":
    unittest.main()
