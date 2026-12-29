import unittest

import torch

from research.battle61 import fight
from research.deck61 import draw
from research.exchange61 import clear
from research.league61 import decisions
from research.paths61 import Paths, eligibility
from research.train60 import demo
from research.world61 import Galaxy, finish


class Adversarial(unittest.TestCase):
    def test_market_cross_batch_isolation(self):
        c = torch.tensor([[0, 200, 0], [0, 50, 0]])
        q = torch.tensor([[7, 0, 0], [10, 0, 0]])
        b = torch.tensor([[0, 8, 0], [0, 12, 0]])
        args = (c, q, b, q, c + 100, q + 30, torch.tensor([9, 19]))
        both = clear(*args, 10)
        for i in range(2):
            one = clear(*(x[i : i + 1] for x in args), 10)
            for a, v in zip(both, one):
                self.assertTrue(torch.equal(a[i : i + 1], v))
        self.assertTrue(torch.equal(both[1].sum(1), q.sum(1)))
        self.assertTrue(torch.equal(both[0].sum(1) + both[-1], c.sum(1)))

    def test_defense_not_zero_and_dead_cannot_attack(self):
        fleet = torch.tensor([[2, 40, 999]])
        attack = torch.zeros(1, 3, 3, dtype=torch.bool)
        attack[0, 0, 1] = attack[0, 2, 1] = True
        loss, delta = fight(
            fleet,
            fleet * 0 + 100,
            torch.tensor([[3, 3, 0]]),
            attack,
            torch.zeros_like(attack),
        )
        self.assertEqual(delta.tolist(), [[0, 0, 0]])
        self.assertEqual(loss[0, 2].item(), 0)
        self.assertGreater(loss[0, 0].item(), 0)

    def test_preferences_do_not_rig_draw(self):
        known = torch.zeros(2, 3, 12, dtype=torch.bool)
        noise = torch.arange(72).view(2, 3, 12) + 1
        w = torch.ones(12, dtype=torch.long)
        a = draw(known, noise[..., 0] * 0, w, noise)[0]
        b = draw(known, noise[..., 0] * 0 + 3, w, noise)[0]
        self.assertTrue(torch.equal(a, b))
        self.assertTrue((a < 4).all())

    def test_office_and_perks_and_bio(self):
        yes = torch.ones(1, 4, dtype=torch.bool)
        no = ~yes
        perks = torch.tensor([[2, 3, 3, 3]])
        allow = eligibility(
            perks,
            yes,
            torch.tensor([[0, 1, 0, 0]]).bool(),
            no,
            no,
            torch.tensor([[0, 0, 0, 1]]).bool(),
            no,
            no,
            yes[..., None],
        )
        self.assertEqual(
            allow.long().tolist(), [[[0, 0, 0], [0, 0, 0], [1, 1, 0], [1, 1, 1]]]
        )

    def test_three_distinct_terminals(self):
        x = torch.tensor([[1, 2, 3]])
        z = x * 0
        yes = x > 0
        p = Paths(z)
        legal = yes[..., None].expand(1, 3, 3)
        p.enter(x, legal, yes)
        p.enter(x.flip(1), legal, yes)
        self.assertTrue(torch.equal(p.route, x))
        p.points[:] = 65000
        p.peak[:] = 4
        inputs = dict(
            alive=yes,
            fund=yes,
            bio=~yes,
            food=z + 25000,
            metal=z + 25000,
            tech=z,
            science=z,
            kills=z,
            captured=z,
            consumed=z,
            worlds=z + 5,
            might=z,
            breach=~yes,
            black_hole=~yes,
            hunt=yes,
        )
        for _ in range(15):
            self.assertFalse(p.advance(**inputs)[2].any())
        self.assertEqual(p.stage.tolist(), [[0, 0, 4]])
        p.dark[:] = 140000
        for _ in range(10):
            won = p.advance(**inputs)[2]
        self.assertEqual(won.tolist(), [[True, False, False]])
        self.assertEqual(p.spent_dark.tolist(), [[140000, 1000, 0]])
        self.assertEqual(p.spent_metal.tolist(), [[0, 50000, 0]])
        self.assertEqual(p.spent_food.tolist(), [[0, 0, 150000]])
        self.assertEqual(p.loaded.tolist(), [[0, 4, 0]])
        inputs.update(black_hole=yes, might=z + 5000)
        self.assertEqual(p.advance(**inputs)[2].tolist(), [[True, True, False]])
        self.assertTrue(p.advance(**inputs)[2].all())
        inputs.update(alive=~yes)
        self.assertFalse(p.advance(**inputs)[2].any())

    def test_not_a_win_on_timeout_or_extinction_or_dead_high_score(self):
        land = torch.tensor([[1, 1, 0], [1, 0, 0], [0, 0, 0], [1, 1, 0]])
        false = torch.zeros_like(land).bool()
        score = torch.tensor([[1, 1, 999]] * 4)
        result, won = finish(land, score, false, True, torch.tensor([0, 10, 0, 0]))
        self.assertEqual(result.tolist(), [6, 4, 3, 6])
        self.assertFalse(won[:, 2].any())
        self.assertFalse(won[1:3].any())
        self.assertTrue(won[0, :2].all())

    def test_repeatable_step(self):
        seats = demo()["second"]["empires"]
        g = Galaxy(seats, [15, 15], turns=1, arrival=0, scale=1)
        styles = g.z
        obs = g.observe()
        obs["land"].zero_()
        self.assertTrue(g.land.min() > 0)
        plan = decisions(g, styles)
        reward, result = g.step(plan)
        self.assertEqual(int(g.error), 0)
        self.assertTrue(torch.equal(reward[0], reward[1]))
        self.assertTrue((result > 0).all())
        with self.assertRaises(ValueError):
            g.step(plan)
