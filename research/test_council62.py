import unittest

import torch

from research.congress62 import assign, congress
from research.council62 import Campaign
from research.env60 import FEATURES
from research.industrial56 import S
from research.policy60 import Policy
from research.train60 import demo
from research.world61 import Galaxy


def example():
    seats = demo()["second"]["empires"]
    g = Galaxy(seats, [1, 1], turns=6, arrival=60)
    kind = torch.arange(4)[None, :].expand_as(g.z)
    assisted = torch.tensor([False, True])
    c = Campaign(
        g,
        kind,
        kind,
        kind + 1,
        kind == 3,
        torch.tensor([0, 0]),
        assisted,
        Policy(FEATURES),
    )
    return g, c


class CampaignTests(unittest.TestCase):
    def test_crossed_roster(self):
        seats = [
            {"authority": "auth_hive_mind" if i < 3 else "auth_democratic"}
            for i in range(16)
        ]
        seen = set()
        for seed in range(32):
            profile = assign(seats, seed)
            self.assertEqual(profile, assign(seats, seed))
            self.assertEqual(len(set((t, g) for t, g, p in profile)), 16)
            self.assertTrue(all(p <= 2 for t, g, p in profile[:3]))
            seen.update(profile)
        self.assertEqual(len(seen), 64)

    def test_all_seats_and_no_dead_orders(self):
        g, c = example()
        g.alive[1, 0] = False
        plan = c.plan(g)
        self.assertEqual(c.neural_calls.tolist(), [[0] * 4, [0, 1, 1, 1]])
        self.assertEqual(c.turns.sum().item(), 7)
        self.assertEqual(c.counts.sum().item(), 7)
        self.assertEqual(tuple(plan["industry"].shape), (2, 4))

    def test_one_project_cost_and_no_bypassing(self):
        g, c = example()
        s = g.e.s
        s.picks.fill_(12)
        s.techs.fill_(4)
        s.stock[:, 7] = 1500 * S
        s.stock[0, 7] = 999 * S
        s.picks[1] = 11
        before = s.shares.sum(1)
        c.prepare(g, g.alive)
        c.prepare(g, g.alive)
        self.assertEqual(c.path.tolist(), [[0, 0, 3, 0], [1, 2, 3, 0]])
        self.assertTrue(torch.equal(s.shares.sum(1), before))
        self.assertEqual(int(s.stock[2, 7]), 500 * S)
        self.assertEqual(int(s.stock[0, 7]), 999 * S)
        self.assertEqual(int(g.error), 0)

    def test_last_hub_does_not_end_campaign(self):
        g, c = example()
        active = g.result == 0
        c.arrive(g, active)
        for i in range(5):
            incoming = g.hazard > 0
            self.assertTrue(incoming.all())
            g.hazard.zero_()
            c.respond(g, incoming)
            if i < 4:
                self.assertFalse(c.end.any())
                self.assertTrue((g.hazard > 0).all())
            g.turn += 1
        self.assertEqual(c.broken.tolist(), [5, 5])
        self.assertEqual(c.end.tolist(), [2225, 2225])
        c.arrive(g, active)
        self.assertFalse(g.hazard.any())

    def test_matched_tournament(self):
        data = congress(demo()["second"]["empires"], Policy(FEATURES), seeds=1, turns=1)
        self.assertEqual(data["rows"], 8)
        self.assertEqual({x["seed"] for x in data["records"]}, {1437})
        self.assertEqual(data["records"][-1]["scenario"], "late_defense")
        for a, b in zip(data["records"][::2], data["records"][1::2]):
            self.assertEqual(a["objectives"], b["objectives"])
            self.assertEqual(a["preferred"], b["preferred"])
            self.assertEqual(a["style"], b["style"])
            self.assertEqual(sum(a["calls"]), 0)
            self.assertEqual(b["calls"], b["active"])
