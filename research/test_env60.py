import unittest

import torch

from .env60 import FEATURES, Economy
from .industrial56 import simulate
from .test_industrial56 import sample


class EnvironmentTests(unittest.TestCase):
    def test_reference_parity_and_partial_tail(self):
        seats = [sample(), sample(True)]
        env = Economy(seats, months=25)
        start = env.value()
        ledger = []
        total = torch.zeros(2, dtype=torch.double)
        for k in (12, 24, 25):
            obs, reward, done, info = env.step(torch.zeros(2, dtype=torch.long), trace=True)
            self.assertEqual(obs.shape, (2, FEATURES))
            self.assertEqual(obs.dtype, torch.float32)
            self.assertTrue(torch.isfinite(obs).all())
            self.assertEqual(info["month"], k)
            self.assertEqual(done, k == 25)
            ledger.append(info["ledger"])
            total += reward
        self.assertTrue(torch.equal(torch.cat(ledger), simulate(seats, 25, device="cpu")[0]))
        torch.testing.assert_close(total, env.value() - start)
        self.assertRaises(RuntimeError, env.step, torch.zeros(2, dtype=torch.long))

    def test_counterfactual_isolation_and_scalar_equivalence(self):
        env = Economy([sample(True)], months=24)
        obs = env.observation().clone()
        q = env.counterfactual()
        self.assertEqual(tuple(q.shape), (1, 6))
        self.assertTrue(torch.equal(obs, env.observation()))
        self.assertEqual(env.s.elapsed, 0)
        for i in (0, 1, 4):
            probe = env.fork()
            a = probe.step(torch.tensor([i]))[1]
            b = probe.step(torch.tensor([0]))[1]
            torch.testing.assert_close(q[:, i], a + b)

    def test_replay_and_permutation(self):
        a = Economy([sample(True), sample()], months=18, interval=6)
        b = Economy([sample(), sample(True)], months=18, interval=6)
        for pair in ([1, 3], [5, 2], [0, 0]):
            x = a.step(torch.tensor(pair), trace=True)
            y = b.step(torch.tensor(pair[::-1]), trace=True)
            self.assertTrue(torch.equal(x[3]["ledger"], y[3]["ledger"].flip(1)))
            torch.testing.assert_close(x[1], y[1].flip(0))

    def test_invalid_action_does_not_advance(self):
        env = Economy([sample()])
        for bad in (
            [-1],
            torch.tensor([6]),
            torch.tensor([True]),
            torch.tensor([1.0]),
            torch.tensor([[1]]),
            torch.tensor([-1]),
            torch.tensor([1, 2]),
        ):
            self.assertRaises(ValueError, env.step, bad)
        self.assertEqual(env.s.elapsed, 0)
        self.assertRaises(ValueError, Economy, [dict(sample(), future_stock=[99])])

    def test_repeated_intents_do_not_compound(self):
        from .intent60 import apply

        env = Economy([sample(), sample(True)])
        base = env.s.shares.clone()
        for k in (1, 2, 3, 4, 5, 0):
            action = torch.tensor([k, k])
            apply(env.b, env.s, env.f, action)
            first = env.s.shares.clone()
            apply(env.b, env.s, env.f, action)
            self.assertTrue(torch.equal(env.s.shares, first))
            self.assertTrue(torch.equal(base.sum(1), first.sum(1)))
            self.assertTrue((first >= 0).all())
        self.assertTrue(torch.equal(base, env.s.shares))
