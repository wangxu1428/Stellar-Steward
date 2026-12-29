"""Unit tests for policy60."""

import json
import unittest

import torch

from research.policy60 import Policy, choose, fit


class Policy60Tests(unittest.TestCase):
    def test_learning_replay_and_inputs(self):
        x = torch.tensor([[-2.0, 0.0], [-1.0, 0.0], [1.0, 0.0], [2.0, 0.0]])
        q = torch.zeros((4, 7))
        q[:2, 1] = 4
        q[2:, 3] = 4
        xc, qc = x.clone(), q.clone()
        state = torch.random.get_rng_state().clone()
        a, s = fit(x, q, seed=91, epochs=180)
        self.assertTrue(torch.equal(state, torch.random.get_rng_state()))
        b, t = fit(x, q, seed=91, epochs=180)
        self.assertEqual(s, t)
        self.assertTrue(torch.equal(choose(a, x), choose(b, x)))
        self.assertEqual(choose(a, x).tolist(), [1, 1, 3, 3])
        self.assertLess(s["loss_after"], s["loss_before"])
        json.dumps(s, allow_nan=False)
        self.assertTrue(torch.equal(x, xc))
        self.assertTrue(torch.equal(q, qc))

    def test_constant_tie_and_margin(self):
        x = torch.zeros((3, 2))
        q = torch.full((3, 7), 7.0)
        m, s = fit(x, q, epochs=2)
        self.assertEqual(choose(m, x).tolist(), [0, 0, 0])
        self.assertEqual(s["loss_after"], 0.0)
        m = Policy(2)
        with torch.no_grad():
            m.net[-1].bias.copy_(torch.tensor([0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0]))
        self.assertEqual(choose(m, x, 0.1).tolist(), [1, 1, 1])
        self.assertEqual(choose(m, x, 2.0).tolist(), [0, 0, 0])

    def test_rejects_invalid(self):
        with self.assertRaises(ValueError):
            fit(torch.empty((0, 2)), torch.empty((0, 7)))
        with self.assertRaises(ValueError):
            fit(torch.tensor([[float("nan"), 0.0]]), torch.zeros((1, 7)))


if __name__ == "__main__":
    unittest.main()
