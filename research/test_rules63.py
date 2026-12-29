import unittest

import torch

from research.ablation63 import build
from research.env60 import FEATURES
from research.evolve63 import BASE, decide
from research.policy60 import Policy
from research.rules63 import EvidencePaths, Scenario
from research.train60 import demo


def env():
    seats = demo()["second"]["empires"] * 4
    return build(
        seats, Policy(FEATURES), [337], 2, "cpu", campaign=Scenario, arrival=0
    )[:2]


class Rules(unittest.TestCase):
    def test_first_gate_needs_egg_and_points(self):
        z = torch.zeros((1, 16), dtype=torch.long)
        p = EvidencePaths(z)
        p.route.fill_(3)
        p.points.fill_(50000)
        p.promote(z.bool(), z)
        self.assertFalse(p.peak.any())
        p.stage.fill_(1)
        p.promote(z.bool(), z)
        self.assertTrue((p.peak == 1).all())
        p.stage.fill_(2)
        p.promote(z.bool(), z)
        self.assertTrue((p.peak == 2).all())
        p.promote(~z.bool(), z)
        self.assertTrue((p.peak == 2).all())
        for i in [3, 4]:
            p.promote(~z.bool(), z + 1)
            self.assertTrue((p.peak == i).all())

    def test_invoice_and_growing_pains(self):
        g, c = env()
        p = g.paths
        p.route.fill_(3)
        g.profiles["bio"] = g.alive.clone()
        g.profiles["bio"][:, 4:] = False
        z = g.z
        g.war[:, 0, 5] = True
        c.record(g, z + 1, z + 100, z + 2)
        self.assertEqual(int(p.events[0, 0]), 125)
        self.assertEqual(int(p.events[0, 5]), 0)
        self.assertEqual(int(p.award(g.alive, g.alive, z)[0, 0]), 150)
        self.assertEqual(int(p.award(g.alive, g.alive, z + 1)[0, 0]), 1200)
        g.war[:, 0, 1] = True
        c.record(g, z, z + 1, z + 1)
        self.assertEqual(int(p.events[0, 0]), 75)
        c.record(g, z, z + 1, z)
        self.assertFalse(p.activity(g.alive, z + 1, g.alive).any())
        p.size = z.clone()
        p.size[1] = 1000
        for _ in range(19):
            self.assertFalse(p.grow(g.alive).any())
        self.assertEqual(p.grow(g.alive)[:, 0].tolist(), [True, False])

    def test_truce_and_offer_limit(self):
        g, c = env()
        contact = c.contact
        offers = torch.ones_like(g.pact)
        g.war[:, 0, 1] = g.war[:, 1, 0] = True
        g.noise = lambda *args: torch.full_like(g.trust, 999999)
        for i in range(3):
            want = torch.zeros_like(g.war)
            want[:, 0, 1] = True
            trust, pact, can, effective = contact.relations(
                g, g.alive, offers, want, g.hazard > 0
            )
            self.assertEqual(bool((effective & can)[0, 0, 1]), i == 2)
            g.war.zero_()
            g.trust, g.pact = trust, pact
        for _ in range(6):
            g.trust, g.pact, *_ = contact.relations(
                g, g.alive, offers, want, g.hazard > 0
            )
        self.assertLessEqual(int(g.pact.sum(2).max()), 1)

    def test_hub_reveal_and_no_free_victory(self):
        g, c = env()
        c.arrive(g, g.result == 0)
        self.assertTrue((g.hazard == 32000).all())
        live = g.hazard > 0
        g.hazard[0] = 8000
        g.hazard[1] = 0
        c.respond(g, live)
        self.assertEqual(c.broken.tolist(), [3, 4])
        self.assertEqual(g.hazard.tolist(), [8000, 16000])
        self.assertFalse(c.end.any())
        g.hazard.zero_()
        c.respond(g, live)
        self.assertEqual(c.broken.tolist(), [4, 5])
        self.assertEqual(c.end.tolist(), [0, 2205])

    def test_noop_and_ascension_slot(self):
        g, c = env()
        g.e.s.picks.fill_(17)
        g.e.s.techs.fill_(8)
        g.e.s.stock[:, 7] = 10**10
        c.prepare(g, g.alive)
        self.assertFalse(c.path.any())
        g.e.s.picks.fill_(18)
        c.prepare(g, g.alive)
        self.assertTrue((c.path > 0).all())
        genes = g.z.new_zeros((*g.z.shape, len(BASE)))
        plan = decide(g, c, genes)
        for order in plan.values():
            self.assertTrue(torch.equal(order[0], order[1]))
        g.step(plan)
        self.assertTrue(torch.equal(g.score[0], g.score[1]))
        self.assertFalse(int(g.error))
