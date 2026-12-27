"""Offline tests. Installation-dependent checks require 4.6.2 via STELLARIS_ROOT."""
import json
import math
import unittest

if __package__:
    from . import combat25 as combat
else:
    import combat25 as combat


class LayerTests(unittest.TestCase):
    def test_layer_flow_conserves_raw(self):
        for s in (0, .25, 1):
            for a in (0, .75, 1):
                for hp in ((10, 10, 10), (0, 10, 10), (10, 0, 10), (0, 0, 10)):
                    f = (1.5, .5, 2)
                    rates = combat.layers(100, s, a, f, hp)
                    self.assertAlmostEqual(sum(r/m for r, m in zip(rates, f)), 100)
                    for v, h in zip(rates, hp):
                        if not h:
                            self.assertEqual(v, 0)

    def test_sequential_no_penetration(self):
        y = combat.drain((100, 60, 50), [(10, 0, 0, (.5, 2, 1))])
        self.assertEqual([p["duration"] for p in y["phases"]], [20, 3, 5])
        self.assertEqual(y["work"], 28)
        self.assertEqual(y["remaining"], (0, 0, 0))

    def test_bypass_hull_dies_first(self):
        y = combat.drain((100, 50, 8), [(16, .5, .5, (1, 1, 1))])
        self.assertEqual(y["work"], 2)
        self.assertEqual(y["remaining"], (84, 42, 0))

    def test_tied_shield_armor_and_two_weapons(self):
        y = combat.drain((50, 50, 20), [(10, 0, 0, (1, 1, 1)),
                                         (10, 1, 0, (1, 1, 1))])
        self.assertEqual(y["work"], 6)
        self.assertEqual(len(y["phases"]), 2)
        self.assertEqual(y["phases"][0]["rates"], (10, 10, 0))

    def test_stalled_layer(self):
        y = combat.drain((10, 10, 10), [(1, 0, 0, (1, 0, 1))])
        self.assertIsNone(y["work"])
        self.assertEqual(y["remaining"], (0, 10, 10))


class Vanilla462(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = combat.load()

    def test_sources_and_fleets(self):
        d = self.data
        self.assertEqual(d["formations"], dict(roaming=(5, 10), guard=(16, 35),
                                               combined=(26, 55)))
        for name, pools, evade in [("large", (9360, 9360, 2000), .25),
                                    ("small", (3120, 3120, 800), .44)]:
            ship = d["targets"][name]
            self.assertEqual(ship["hp"], pools)
            self.assertEqual(ship["hardening"], (.16, .16))
            self.assertAlmostEqual(ship["evasion"], evade)
        self.assertEqual(d["targets"]["large"]["guns"]["LARGE_PLASMA_3"], 2)
        self.assertEqual(d["targets"]["small"]["guns"]["ENERGY_TORPEDO_2"], 1)

    def test_costs_and_supply(self):
        for key, alloy, power in [("disruptor2", 1509, 55), ("disruptor3", 1689, 1),
                                  ("swarmer1", 1509, 175), ("swarmer2", 1689, 133)]:
            ship = self.data["designs"][key]
            self.assertEqual(ship["cost"]["alloys"], alloy)
            self.assertEqual(ship["power"], power)
            self.assertEqual(ship["command"], 3)
            self.assertEqual(ship["build_days"], 240)
            self.assertEqual(ship["hp"], (2400, 1440, 2400))
            self.assertIn("tech_antimatter_power", ship["direct_techs"])
        self.assertEqual(self.data["designs"]["disruptor2"]["cost"]["rare_crystals"], 3.75)
        self.assertAlmostEqual(self.data["designs"]["swarmer2"]["cost"]["volatile_motes"],
                               6*.938)

    def test_direct_formula_hull_first(self):
        # Hull fails before either defence for the two default opponents.
        for formation, (large, small) in self.data["formations"].items():
            y = combat.screen(self.data, "disruptor2", formation, salvo_budget=10)
            expected = (large*2000 + small*800)/(6*19*.44*.44)
            self.assertAlmostEqual(y["equivalent_volleys"], expected)
            self.assertAlmostEqual(y["cruiser_clock"], expected*34/1.1)
            self.assertEqual(y["ideal_hulls"], math.ceil(expected/10))
            for t in y["outgoing"].values():
                self.assertGreater(min(t["remaining"][:2]), 0)
                self.assertEqual(t["hit"], 1)
                for v, expected_hit in zip(t["initial_volley"], (79.8, 28.0896, 22.0704)):
                    self.assertAlmostEqual(v, expected_hit)

    def test_missiles_armor_before_hull(self):
        y = combat.screen(self.data, "swarmer1")
        # Shield remains when armor and hull are down. Small enemy hit = .96.
        expected = (5*(9360+2000) + 10*(3120+800)/.96)/(6*43*.84)
        self.assertAlmostEqual(y["equivalent_volleys"], expected)
        self.assertAlmostEqual(y["outgoing"]["small"]["hit"], .96)
        self.assertIsNone(y["ideal_hulls"])
        half = combat.screen(self.data, "swarmer1", missile_survival=.5)
        self.assertAlmostEqual(half["equivalent_volleys"], expected*2)
        blocked = combat.screen(self.data, "swarmer1", missile_survival=0)
        self.assertIsNone(blocked["equivalent_volleys"])

    def test_range_windows(self):
        far = combat.screen(self.data, distance=100, salvo_budget=1)
        self.assertIsNone(far["equivalent_volleys"])
        self.assertIsNone(far["ideal_hulls"])
        near = combat.screen(self.data, distance=35)
        weapons = {w["weapon"] for w in near["incoming"]["weapons"] if w["in_range"]}
        self.assertNotIn("ENERGY_TORPEDO_2", weapons)
        self.assertNotIn("LARGE_PLASMA_3", weapons)
        self.assertIn("ENERGY_LANCE_1", weapons)
        self.assertIsNotNone(combat.screen(self.data, "swarmer1", distance=132)["cruiser_clock"])
        self.assertIsNone(combat.screen(self.data, "swarmer1", distance=133)["cruiser_clock"])

    def test_independent_attack_defence_multipliers(self):
        base = combat.screen(self.data)
        y = combat.screen(self.data, layer_scale=(2, 2, 2), enemy_damage_factor=4)
        self.assertAlmostEqual(y["equivalent_volleys"], 2*base["equivalent_volleys"])
        self.assertAlmostEqual(y["incoming"]["work"], base["incoming"]["work"]/4)
        y = combat.screen(self.data, damage_factor=2)
        self.assertAlmostEqual(y["equivalent_volleys"], base["equivalent_volleys"]/2)
        self.assertEqual(base["incoming"], y["incoming"])

    def test_alternate_hardening_and_sensitivity(self):
        base = combat.screen(self.data)
        mult = combat.screen(self.data, hardening="multiply")
        hard = combat.screen(self.data, extra_hardening=(.1, .1))
        self.assertAlmostEqual(mult["outgoing"]["large"]["penetration"][0], .6*.84)
        self.assertLess(mult["cruiser_clock"], base["cruiser_clock"])
        self.assertGreater(hard["cruiser_clock"], base["cruiser_clock"])
        self.assertAlmostEqual(combat.screen(self.data, "swarmer1", evasion_delta=.2)
                               ["outgoing"]["small"]["hit"], .76)
        ratio = combat.screen(self.data, "swarmer1")["cruiser_clock"]/base["cruiser_clock"]
        self.assertAlmostEqual(combat.screen(self.data, "swarmer1", missile_survival=ratio)
                               ["cruiser_clock"], base["cruiser_clock"])

    def test_report_serializable_and_consistent(self):
        data = combat.report(self.data)
        json.dumps(data, allow_nan=False)
        self.assertEqual(len(data["rows"]), 4*3*len(data["variants"]))
        y = [combat.screen(self.data, "swarmer2", formation)["equivalent_volleys"]
             for formation in ("roaming", "guard", "combined")]
        self.assertAlmostEqual(y[0]*2+y[1], y[2])

    def test_invalid_input(self):
        for kw in [dict(layer_scale=(1, 2)), dict(layer_scale=(1, -1, 1)),
                   dict(missile_survival=1.5), dict(hardening="unexpected"),
                   dict(distance=-1), dict(salvo_budget=0), dict(enemy_damage_factor=math.nan)]:
            with self.assertRaises(ValueError):
                combat.screen(self.data, **kw)


if __name__ == "__main__":
    unittest.main()
