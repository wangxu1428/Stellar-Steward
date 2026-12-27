"""Synthetic parity checks. No profile, save, console or game process access."""
import unittest
import re

from lab.parity import (GA_BONUS, ParityError, compare_parity, parity_effect,
                        parity_files, parse_parity, parse_parity_series)


HASH = "a" * 64
PAIR = dict(player_sha256=HASH, automated_sha256=HASH)
HEADER = "[04:47:40][effect_impl.cpp:22746]: [2200.1.1] Log effect, file: events/sstft_events.txt line: 5. "


def record(tag="control", *, flags=None, active=(), values=None, omitted=(), date="2200.01.01"):
    """Resolve log placeholders as the engine would on a known control."""
    flags = {"grand_admiral": True} | (flags or {})
    stats = {"country_naval_cap_mult": 0.15, "all_technology_research_speed": 0.1,
             "num_owned_colonies": 1, "num_ships": 11, "used_naval_capacity_integer": 15,
             "max_naval_capacity": 58, "crisis_strength_scale": 25, "tech_costs_scale": 1} | (values or {})
    text = []
    for msg in re.findall(r'log = "([^"]+)"', parity_effect(tag)):
        kind, key, *tail = msg.split("|")[2:]
        if key in omitted:
            continue
        if kind in ("FLAG", "HAS"):
            boolean = flags.get(key, False) if kind == "FLAG" else key in active
            if str(int(boolean)) != tail[0]:
                continue
        if kind == "VALUE":
            msg = msg.replace(tail[0], str(stats.get(key, 0)))
        text.append(HEADER.replace("2200.1.1", date) + msg.replace("[GetDate]", date))
    return "\n".join(text)


def read(**settings):
    return parse_parity(record("automated", **settings), "automated")


class ParityTests(unittest.TestCase):
    def setUp(self):
        self.control = parse_parity(record(), "control")

    def test_script_reads_only(self):
        script = parity_effect("run03")
        self.assertEqual(script.count("{"), script.count("}"))
        self.assertNotRegex(script, r"\b(add_modifier|remove_modifier|set_variable|change_variable|clear_variable|set_country_flag|add_resource)\b")
        for word in ("is_ai = yes", "is_difficulty = 6", "is_subject = yes",
                     "has_modifier = difficulty_grand_admiral", "has_modifier = difficulty_grand_admiral_npc",
                     "has_modifier = difficulty_cadet_player", "has_modifier = difficulty_civilian_player"):
            self.assertIn(word, script)
        files = parity_files()
        values = files["common/script_values/sstlab_parity.txt"]
        loc = files["common/scripted_loc/sstlab_parity.txt"]
        self.assertEqual(set(re.findall(r"\[This\.(GetSstpr\w+)\]", script)), set(re.findall(r"name = (GetSstpr\w+)", loc)))
        for key in (*GA_BONUS, "all_technology_research_speed", "difficulty_modifier_mult"):
            self.assertIn("modifier:" + key, values)
        self.assertNotIn("all_technology_research_speed", GA_BONUS)
        self.assertEqual(GA_BONUS["station_researchers_produces_mult"], 1)
        self.assertEqual(GA_BONUS["starbase_shipyard_build_cost_mult"], -.4)
        self.assertEqual(GA_BONUS["ships_upkeep_mult"], -.4)
        for bad in ('x" }', "../x", "x\n", None, "x|y"):
            with self.assertRaises(ParityError):
                parity_effect(bad)

    def test_active_bonus_needs_no_inference(self):
        for key in ("difficulty_grand_admiral", "difficulty_cadet_player", "difficulty_admiral_npc"):
            measured = read(active=[key])
            self.assertIs(measured["has_modifier"][key], True)
            self.assertEqual(measured["status"], "boosted")
            self.assertEqual(compare_parity(self.control, measured)["status"], "boosted")

    def test_no_boolean_alone_establishes_parity(self):
        for ai in (True, False):
            x = read(flags={"is_ai": ai})
            self.assertEqual(x["status"], "unknown")
            self.assertEqual(compare_parity(self.control, x)["status"], "unknown")
            wrong = dict(PAIR, automated_sha256="f"*64)
            self.assertEqual(compare_parity(self.control, x, **wrong)["status"], "unknown")
            result = compare_parity(self.control, x, **PAIR)
            self.assertEqual(result["status"], "no_observed_bonus" if ai else "no_observed_bonus_on_human_country")
            self.assertIs(result["controller_verified"], False)

    def test_exact_numeric_signature_is_independent_of_named_flags(self):
        full = {k: self.control["modifiers"][k] + bonus for k, bonus in GA_BONUS.items()}
        x = read(values=full | {"max_naval_capacity": 116})
        self.assertEqual(x["status"], "unknown")
        matched = compare_parity(self.control, x, **PAIR)
        self.assertEqual(matched["status"], "boosted")
        self.assertAlmostEqual(matched["delta"]["ships_upkeep_mult"], -.4)
        # A single changed stat or a fresh-load 2x naval cap is not this vector.
        for changes in ({"max_naval_capacity": 116}, {"country_resource_max_add": 10000},
                        {"all_technology_research_speed": 0.15}):
            self.assertEqual(compare_parity(self.control, read(values=changes), **PAIR)["status"], "unknown")

    def test_missing_and_changed_context(self):
        for settings in (dict(date="2201.01.01"), dict(flags={"is_multiplayer": True}),
                         dict(flags={"grand_admiral": False}), dict(values={"crisis_strength_scale": 10}),
                         dict(flags={"is_ironman": True}), dict(values={"num_owned_colonies": 3}),
                         dict(omitted=["difficulty_civilian_player"]), dict(values={"ships_upkeep_mult": "?"}),
                         dict(omitted=["is_ai"]), dict(omitted=["country_naval_cap_mult"])):
            with self.subTest(settings=settings):
                result = compare_parity(self.control, read(**settings), **PAIR)
                self.assertEqual(result["status"], "unknown")
                self.assertTrue(result["reasons"])
        self.assertEqual(compare_parity(read(flags={"is_ai": True}), read(), **PAIR)["status"], "unknown")
        blank = dict(country_naval_cap_mult=0, all_technology_research_speed=0)
        self.assertEqual(compare_parity(read(values=blank), read(values=blank), **PAIR)["status"], "unknown")

    def test_order_unknown_and_malformed(self):
        a, b = record(), record(date="2201.01.01")
        lines = a.splitlines()
        for text in (a + "\n" + a, b + "\n" + a, "\n".join(lines[:-1]),
                     a.replace("|58", "|nan"), a.replace("|58", "|58K"), a.replace("|58", "|1e4"),
                     "\n".join(lines[:2] + lines[1:]), a.replace("|is_ai|0", "|is_ai|invalid"),
                     a.replace("[2200.01.01]", "[2201.01.01]", 1)):
            with self.assertRaises(ParityError):
                parse_parity_series(text, "control")
        combined = a + "\n" + record("separate") + "\n" + b
        self.assertEqual(len(parse_parity_series(combined, "control")), 2)
        self.assertEqual(parse_parity_series(combined, "missing"), [])
        with self.assertRaises(ParityError):
            parse_parity(combined, "control")
        # Existing logs can tell us the game AI flag but cannot prove fairness.
        self.assertEqual(parse_parity_series(HEADER + "SSTAI|0|2200.01.01", "control"), [])


if __name__ == "__main__":
    unittest.main()
