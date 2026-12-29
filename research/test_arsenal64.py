import unittest
from copy import deepcopy

from research.ablation63 import build
from research.arsenal64 import Calibrated, S
from research.cause64 import exchange
from research.env60 import FEATURES
from research.paths61 import GENESIS, NEMESIS
from research.planning56 import progress, start_ships
from research.policy60 import Policy
from research.train60 import demo


def example():
    seats = demo()["second"]["empires"] * 4
    g, c, _ = build(seats, Policy(FEATURES), [364], 1, "cpu", campaign=Calibrated)
    y = c.yard
    y.bio.zero_()
    return g, c.yard, g.e.s


class HullTests(unittest.TestCase):
    def test_research_spends_and_releases(self):
        g, y, s = example()
        g.paths.route.fill_(GENESIS)
        y.begin(s, g.alive)
        points = s.research + 75000 * S
        left = y.research(points, g.e.f.technology)
        self.assertTrue((left[:, 0] == 65000 * S).all())
        self.assertTrue((left[:, 2] == 75000 * S).all())
        self.assertTrue((y.completed == 1).all())
        self.assertTrue((y.research(points, g.e.f.technology) == points).all())
        g.paths.peak.fill_(1)
        y.begin(s, g.alive)
        left = y.research(points, g.e.f.technology)
        self.assertTrue((left[:, 2] == 5000 * S).all())
        self.assertTrue((y.hull == 1).all())
        self.assertTrue((y.committed == 130000 * S).all())
        self.assertTrue((y.kind == 0).all())
        y.begin(s, g.alive)
        self.assertTrue((y.kind == 4).all())

    def test_threshold_alone_cannot_skip_technology(self):
        g, y, s = example()
        p = g.paths
        p.route.fill_(GENESIS)
        p.points.fill_(90000)
        y.begin(s, g.alive)
        p.promote(g.alive, g.z + 100)
        self.assertFalse(p.peak.any())
        p.peak.fill_(4)
        y.physics.fill_(4)
        self.assertFalse(p.needle_ready().any())
        y.physics.fill_(5)
        self.assertFalse(p.needle_ready().any())
        y.theses.fill_(2)
        self.assertTrue(p.needle_ready().all())

    def test_theses_share_physics_and_gate_level_five(self):
        g, y, s = example()
        p = g.paths
        p.route.fill_(GENESIS)
        p.peak.fill_(3)
        p.points.fill_(60000)
        y.physics.fill_(4)
        y.hull.fill_(3)
        for i, price in enumerate((75000, 145000, 300000)):
            y.begin(s, g.alive)
            points = s.research * 0
            points[:, 0] = (price - 1) * S
            y.research(points, g.e.f.technology)
            self.assertTrue((y.theses == i).all())
            points[:, 0] = 2 * S
            left = y.research(points, g.e.f.technology)
            self.assertTrue((left[:, 0] == S).all())
            self.assertTrue((y.research(points, g.e.f.technology) == points).all())
            p.promote(g.alive, g.z + 1)
            self.assertTrue((p.peak == (3 if i == 0 else 4)).all())
            self.assertTrue((p.needle_ready() == (i == 2)).all())
        self.assertTrue((p.points == 63000).all())
        self.assertTrue((y.committed == 520000 * S).all())

    def test_war_minerals_and_losses(self):
        g, y, s = example()
        g.paths.route.fill_(NEMESIS)
        g.paths.peak.fill_(2)
        y.begin(s, g.alive)
        s.ship_gate.zero_()
        s.ship_clock.zero_()
        s.elapsed = 480
        s.support_start.fill_(20)
        s.net.zero_()
        stock = s.stock.clone() * 0
        stock[:, 1] = 549 * S
        start_ships(g.e.b, s, g.e.f, stock)
        self.assertFalse(s.ship_work.any())
        stock[:, 1] = 550 * S
        start_ships(g.e.b, s, g.e.f, stock)
        self.assertFalse(stock.any())
        self.assertTrue((y.debit[:, 1] == 550 * S).all())
        self.assertTrue((s.ship_clock.sum(1) == 2).all())
        progress(s)
        self.assertFalse(y.count.any())
        progress(s)
        self.assertTrue((y.count[:, 2] == 1).all())
        self.assertTrue((s.naval_gain == 10).all())
        self.assertTrue((y.bill[:, 1] == 2 * S).all())
        g.losses(g.starting + 1)
        self.assertFalse(y.bill.any())
        self.assertTrue((y.lost[:, 2] == 1).all())
        self.assertFalse(s.naval_gain.any())

    def test_biological_build_requires_both(self):
        g, y, s = example()
        p = g.paths
        p.route.fill_(GENESIS)
        p.peak.fill_(1)
        y.hull.fill_(1)
        y.bio.fill_(True)
        y.begin(s, g.alive)
        free = s.ship_clock == 0
        order = y.active
        stock = s.stock * 0
        stock[:, 4] = 200 * S
        self.assertFalse(y.order(s, stock, free, order, s.ships).any())
        stock[:, 2] = 200 * S
        self.assertTrue(y.order(s, stock, free, order, s.ships).all())
        self.assertFalse(stock.any())
        self.assertTrue((y.duration == 10).all())

    def test_grant_once_and_replacement(self):
        g, y, s = example()
        p = g.paths
        p.route.fill_(NEMESIS)
        p.peak.fill_(4)
        y.begin(s, g.alive)
        y.begin(s, g.alive)
        self.assertTrue((y.eaters == 2).all())
        self.assertFalse(s.naval_gain.any())
        g.losses(g.starting + 2)
        y.begin(s, g.alive)
        self.assertFalse(y.eaters.any())
        p.dark.fill_(10000)
        self.assertTrue(y.order(s, s.stock, s.ship_clock == 0, y.active, s.ships).all())
        self.assertTrue((y.duration == 200).all())
        self.assertFalse(p.dark.any())
        self.assertTrue((y.spent_dark == 10000).all())

    def test_no_policy_confound(self):
        seats = [deepcopy(x) for x in demo()["second"]["empires"] * 4]
        base = deepcopy(seats)
        self.assertEqual(exchange(seats, "base"), seats)
        for label in ("lab_mineral", "mine_lab", "minerals", "science"):
            result = exchange(seats, label)
            self.assertEqual(result[2]["initial"], base[2]["initial"])
            self.assertEqual(result[2]["stock"], base[2]["stock"])
        self.assertEqual(seats, base)
