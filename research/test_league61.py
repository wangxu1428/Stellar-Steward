import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import torch

from research.calibration61 import estimate
from research.compare61 import compare
from research.industrial56 import S
from research.league61 import play, select_path
from research.policy60 import Policy
from research.tactics61 import intervene, persona


class CampaignChecks(unittest.TestCase):
    def test_bridge_only_supplies_missing_actions(self):
        policy = Policy(71)
        with torch.no_grad():
            for p in policy.parameters():
                p.zero_()
        obs = {"economy": torch.zeros(1, 5, 71)}
        native = {"industry": torch.tensor([[7, 7, 7, 8, 3]])}
        control = torch.tensor([[0, 1, 2, 2, 2]])
        selected = intervene(native, obs, control, policy)
        self.assertEqual(selected["industry"].tolist(), [[7, 0, 7, 8, 0]])

    def test_no_approval_without_all_pairs(self):
        row = dict(
            seed=0,
            scenario="open",
            controller="baseline",
            focal=0,
            winners=[],
            end="unresolved",
            styles=[0, 1, 2],
            scale=1,
        )
        with self.assertRaises(ValueError):
            compare({"records": [row, row]})
        other = dict(row, controller="network")
        with self.assertRaises(ValueError):
            compare({"records": [row, other, dict(row, seed=1)]})
        result = compare({"records": [row, other]})
        self.assertEqual(result["paired"]["all vs baseline"]["uncertain"], 1)
        self.assertFalse(result["focal_sole_wins"])

    def test_legal_and_locked_choice(self):
        x = dict(
            fleet=torch.tensor([[400, 20, 20, 60]]),
            known=torch.ones((1, 4, 12), dtype=torch.bool),
            stock=torch.zeros((1, 4, 8), dtype=torch.long),
            alive=torch.ones((1, 4), dtype=torch.bool),
            land=torch.full((1, 4), 10),
            pact=torch.zeros((1, 4, 4), dtype=torch.bool),
            legal=torch.ones((1, 4, 3), dtype=torch.bool),
            route=torch.tensor([[0, 0, 0, 3]]),
        )
        x["legal"][0, 1, :] = False
        # Three research cards alone score 114, just below conventional 115.
        self.assertEqual(select_path(x).tolist(), [[1, 0, 0, 3]])
        x["stock"][0, 2, 4] = 400 * S
        self.assertEqual(select_path(x).tolist(), [[1, 0, 2, 3]])
        x["stock"][0, 2, 2] = 20000 * S
        self.assertEqual(select_path(x).tolist(), [[1, 0, 3, 3]])

    def test_rebuild_and_debt(self):
        kind = torch.arange(4)[None, :]
        zeros = kind * 0
        x = dict(
            alive=zeros == 0,
            fleet=zeros + 10,
            war=torch.zeros((1, 4, 4), dtype=torch.bool),
            pact=torch.zeros((1, 4, 4), dtype=torch.bool),
            crisis=torch.tensor([0]),
            ended=torch.tensor([0]),
            stock=torch.zeros((1, 4, 8), dtype=torch.long),
            route=zeros,
            land=zeros + 4,
            threat=zeros > 0,
            stage=zeros,
        )
        x["fleet"][0, 0] = 1
        x["war"][0, 0, 1] = True
        fallback = dict(target=zeros - 1)
        previous = x["fleet"].clone()
        previous[0, 3] = 50
        cooldown = zeros
        for i in range(4):
            orders, previous, cooldown = persona(
                x, kind, 12 + i, fallback, previous, cooldown
            )
            self.assertEqual(int(orders["industry"][0, 2]), 6)
            self.assertEqual(int(orders["target"][0, 3]), -1 if i < 3 else 0)

    def test_exclude_blank_block_and_boundary(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "history.csv"
            with p.open("w", newline="") as f:
                wr = csv.writer(f)
                wr.writerow(["regular", "date", "episode", "flag", "at_war_with"])
                for y in (2260, 2265, 2275, 2280, 2285, 2310, 2315):
                    for i, j in (("a", "b"), ("b", "a"), ("c", "")):
                        wr.writerow(
                            [
                                "True",
                                str(y) + ".01.01",
                                "a" if y < 2300 else "b",
                                i,
                                j if y < 2300 else "",
                            ]
                        )
            q = estimate(p)
            self.assertEqual(q["excluded_blocks"], ["b"])
            self.assertEqual(q["fit"], [[2, 0], [0, 1]])
            self.assertEqual(q["holdout"], q["fit"])

    def test_policy_preconditions(self):
        with self.assertRaises(ValueError):
            play([], 4, archetypes=True)
