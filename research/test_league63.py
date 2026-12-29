import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import torch

from research.ablation63 import build
from research.env60 import FEATURES
from research.evolve63 import BASE
from research.league63 import bind, unused_panel
from research.objectives63 import Bounded
from research.plateau63 import finalists
from research.policy60 import Policy
from research.train60 import demo


class Training(unittest.TestCase):
    def test_no_arbitrary_tiebreak(self):
        a, b = [1] * 8, [2] * 8
        self.assertEqual(
            finalists(dict(population=[BASE, a, b], wins=[3, 3, 3])), [BASE, a, b]
        )
        self.assertEqual(
            finalists(dict(population=[a, BASE, b], wins=[2, 4, 3])), [BASE]
        )
        self.assertEqual(
            finalists(dict(population=[BASE, b, a], wins=[1, 3, 2])), [BASE, b]
        )
        with self.assertRaises(ValueError):
            finalists(dict(population=[BASE, b, a], wins=[0, 0, 0]))

    def test_isolate(self):
        with TemporaryDirectory() as name:
            folder = Path(name)
            bind(folder, {"model": "first"})
            bind(folder, {"model": "first"})
            with self.assertRaises(ValueError):
                bind(folder, {"model": "second"})
        self.assertGreater(unused_panel(2, 8) - unused_panel(1, 8), 8 * 64)
        with self.assertRaises(ValueError):
            unused_panel(0, 1)

    def test_no_double_spent_slot(self):
        seats = demo()["second"]["empires"] * 4
        g, c, _ = build(seats, Policy(FEATURES), [7], 1, "cpu", campaign=Bounded)
        g.e.s.picks.fill_(23)
        self.assertFalse(g.legal().any())
        g.e.s.picks.fill_(24)
        self.assertTrue(g.legal()[..., 1].all())

    def test_credits_require_correct_event(self):
        g, c, _ = build(
            demo()["second"]["empires"] * 4,
            Policy(FEATURES),
            [7],
            2,
            "cpu",
            campaign=Bounded,
        )
        p = g.paths
        p.route[0] = 1
        p.route[1] = 2
        p.eligible_kills.fill_(1)
        p.rivals(g.alive, g.alive, g.z + 6, g.z + 2, g.z + 3, g.z + 8)
        self.assertTrue((p.points[0] == 5).all())
        self.assertTrue((p.points[1] == 630).all())
        self.assertTrue(torch.equal(p.points, p.menace + p.agenda + p.regular))
