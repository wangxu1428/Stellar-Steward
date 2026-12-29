import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import torch

from .advisor60 import replay, restore, review
from .env60 import FEATURES, Economy
from .policy60 import Policy, choose
from .test_industrial56 import sample
from .train60 import demo, run


class PlannerChecks(unittest.TestCase):
    def test_baseline_and_prior_plan_are_retained(self):
        with torch.random.fork_rng(devices=[]):
            torch.random.default_generator.manual_seed(20)
            model = Policy(FEATURES)
        env = Economy([sample()], ["security"], months=25)
        initial = env.observation()
        self.assertRaises(ValueError, review, env, model, torch.ones(1, 2, dtype=torch.long))
        check = review(env, model)
        self.assertTrue(torch.equal(initial, env.observation()))
        self.assertEqual(env.s.elapsed, 0)
        score, log = replay(env, model)
        self.assertEqual(len(log), 3)
        for name in ("incumbent", "baseline", "learned", "best_fixed"):
            self.assertTrue((score + 1e-6 >= check[name]).all())
        self.assertTrue((log[1]["projected"] + 1e-6 >= log[0]["projected"]).all())

    def test_margin_compares_against_baseline(self):
        model = Policy(3)
        with torch.no_grad():
            model.net[-1].weight.zero_()
            model.net[-1].bias.copy_(torch.tensor([1.0, 1.01, 0.0, 0.0, 0.0, 0.0, 0.0]))
        self.assertEqual(choose(model, torch.zeros(1, 3), 0.1).item(), 0)

    def test_holdout_cannot_select_weights(self):
        data = demo()
        with TemporaryDirectory() as td:

            def train(tag):
                p = Path(td) / tag
                evidence, _ = run(data, p, months=12, interval=12, copies=1, rounds=1, epochs=3)
                return evidence, restore(p).state_dict()

            original, weights = train("a")
            for seat in data["second"]["empires"]:
                seat["stock"][0] += 123456
            data["later"] = {"poison": object()}
            again, updated = train("b")
            self.assertEqual(original["selection"], again["selection"])
            for k in weights:
                self.assertTrue(torch.equal(weights[k], updated[k]))
            dir_b = Path(td) / "b"
            receipt = json.loads((dir_b / "seal.json").read_bytes())
            receipt["settings"]["actions"].reverse()
            (dir_b / "seal.json").write_text(json.dumps(receipt))
            self.assertRaises(ValueError, restore, dir_b)

    def test_independent_real_payroll_and_build_effects(self):
        env = Economy([sample(), sample()], months=36)
        start = env.s.stock.clone()
        env.step(torch.tensor([1, 4]))
        self.assertGreater(int(env.s.fleet_start[1]), int(env.s.fleet_start[0]))
        self.assertFalse(torch.equal(env.s.stock[0], env.s.stock[1]))
        self.assertTrue(torch.equal(start[0], start[1]))
        self.assertTrue(torch.equal(env.s.jobs.sum(1), env.s.population))
