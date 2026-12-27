"""Synthetic tests for the additive AI policy. No game or save required."""
from pathlib import Path
import operator
import re
import tempfile
import unittest

if __package__:
    from .ai_native14 import build_policy, PolicyError
else:
    from ai_native14 import build_policy, PolicyError


def _parse(text):
    """Independent strict parser for the generated key/operator/value subset."""
    tokens = iter(re.findall(r'"[^"]*"|[{}]|[<>]=?|=|[^\s{}=<>]+', text))

    def scope(top):
        items = []
        for key in tokens:
            if key == "}":
                assert not top
                return items
            op, arg = next(tokens), next(tokens)
            assert op in ("=", ">", "<", ">=", "<=")
            items.append((key, op, scope(False) if arg == "{" else arg.strip('"')))
        assert top
        return items
    return scope(True)


def _get(items, key):
    found = [v for k, op, v in items if k == key and op == "="]
    assert len(found) == 1, key
    return found[0]


def _allows(items, data, union=False):
    compare = {"=": operator.eq, ">": operator.gt, "<": operator.lt,
               ">=": operator.ge, "<=": operator.le}

    def one(k, op, v):
        if k in ("AND", "OR"):
            return _allows(v, data, k == "OR")
        if k == "resource_income_compare":
            resource = _get(v, "resource")
            (symbol, amount), = [(o, a) for key, o, a in v if key == "value"]
            return compare[symbol](data[resource], float(amount))
        if k in ("any_owned_fleet", "controller"):
            return _allows(v, data)
        if op == "=":
            return data[k] == v
        return compare[op](data[k], float(v))
    return (any if union else all)([one(*row) for row in items])


def _synthetic(game):
    common = game / "common"
    for d in ("ai_budget", "economic_plans", "scripted_variables"):
        (common / d).mkdir(parents=True)
    for resource, name, weight in (("alloys", "01_alloys_budget.txt", 0.42),
                                   ("food", "00_food_budget.txt", 0.37)):
        source = []
        for category in ("ships", "ship_upgrades"):
            if category == "ships":
                gate = ("always = yes" if resource == "alloys" else
                        "OR = { country_uses_bio_ships = yes uses_fauna_ship_sizes = yes }")
            else:
                gate = ("country_uses_bio_ships = yes " if resource == "food" else "") + (
                    "is_at_war = no any_owned_fleet = { can_be_upgraded = yes controller = { is_same_value = root } }")
            bio = "modifier = { country_uses_bio_ships = yes factor = 0.45 }" if resource == "alloys" else ""
            source.append(f"{resource}_expenditure_{category} = {{ # ignore }} malformed comment\n"
                          f"category = {category} type = expenditure resource = {resource} "
                          f"potential = {{ {gate} }} weight = {{ weight = {weight} {bio} }} }}")
        (common / "ai_budget" / name).write_text("\n".join(source), "utf8")
    lines, targets = [], ["energy", "mineral", "consumer_goods", "food", "bio_ships_empire_food"]
    for tier in ("basic", "intermediate", "advanced", "mature", "endgame", "beyond_endgame"):
        lines.append(f'{tier}_economy_plan = {{ ai_weight = {{ weight = 2 }} subplan = {{ set_name = "example" }} }}')
        targets.append(("" if tier == "basic" else tier + "_") + "naval_cap")
    for prefix in ("", "intermediate_", "advanced_"):
        targets += [prefix + "alloy", prefix + "research"]
        if prefix:
            targets.append(prefix + "bioship_food")
    (common / "economic_plans" / "test.txt").write_text("\n".join(lines), "utf8")
    (common / "scripted_variables" / "values.txt").write_text("\n".join(
        f"@economic_plan_{k}_target = {i + 7}" for i, k in enumerate(targets)), "utf8")


class NativePolicyTests(unittest.TestCase):
    def setUp(self):
        base = Path(__file__).resolve().parent / "tmp"
        tmp = tempfile.TemporaryDirectory(prefix="ai-native14-", dir=base if base.is_dir() else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.game, self.mod = self.root / "game", self.root / "mod"
        _synthetic(self.game)
        self.data = dict(has_country_flag="sstlab_policy", is_country_type="default", is_multiplayer="no",
                         always="yes", country_uses_consumer_goods="yes", country_uses_food="yes",
                         country_uses_bio_ships="no", uses_fauna_ship_sizes="no", is_at_war="no",
                         is_nomadic="no", is_same_value="root", can_be_upgraded="yes",
                         energy=35, minerals=42, consumer_goods=1, food=20, alloys=30,
                         years_passed=15, used_naval_capacity_percent=.5)

    def generated(self):
        info = build_policy(self.game, self.mod)
        a, b = [_parse((self.mod / name).read_text("utf8")) for name in info["files"]]
        self.assertEqual((len(a), len(b)), (4, 6))
        return {k: v for k, _, v in a}, {k: v for k, _, v in b}

    def test_all_unflagged_multiplayer_and_nondefault_excluded(self):
        budgets, plans = self.generated()
        clauses = [_get(body, "potential") for body in budgets.values()]
        clauses += [_get(sub, "potential") for plan in plans.values() for _, _, sub in plan]
        self.assertEqual(len(clauses), 82)
        for clause in clauses:
            for key in ("has_country_flag", "is_country_type", "is_multiplayer"):
                self.assertEqual(_get(clause, key), self.data[key])
            for change in (dict(has_country_flag="other"), dict(is_country_type="fallen_empire"),
                           dict(is_multiplayer="yes")):
                self.assertFalse(_allows(clause, self.data | change))

    def test_native_weights_and_mobilization(self):
        budgets, _ = self.generated()
        def weight(resource="alloys", category="ships", **changes):
            entry = budgets[f"sstlab14_{resource}_{category}"]
            context = self.data | changes
            if not _allows(_get(entry, "potential"), context):
                return 0
            scores = _get(entry, "weight")
            v = float(_get(scores, "weight"))
            for key, _, item in scores:
                if key == "modifier" and _allows([row for row in item if row[0] != "factor"], context):
                    v *= float(_get(item, "factor"))
            return v
        for years, scale in ((0, 0), (5, 1), (19, 1), (20, 2), (34, 2), (35, 4), (45, 6), (50, 6)):
            self.assertAlmostEqual(weight(years_passed=years), 0.42 * scale)
        self.assertAlmostEqual(weight(years_passed=2, is_at_war="yes"), .42)
        self.assertEqual(weight(years_passed=12, used_naval_capacity_percent=.6), 0)
        self.assertEqual(weight(years_passed=29, used_naval_capacity_percent=.85), 0)
        self.assertEqual(weight(years_passed=50, used_naval_capacity_percent=1), 0)
        self.assertAlmostEqual(weight(country_uses_bio_ships="yes"), .42 * .45)
        self.assertEqual(weight("food"), 0)
        self.assertAlmostEqual(weight("food", country_uses_bio_ships="yes"), .37)
        self.assertAlmostEqual(weight("food", uses_fauna_ship_sizes="yes"), .37)
        for name in ("energy", "minerals", "food", "consumer_goods", "alloys"):
            self.assertEqual(weight(**{name: -1}), 0)
        self.assertEqual(weight(category="ship_upgrades", years_passed=40, can_be_upgraded="no"), 0)
        self.assertEqual(weight(category="ship_upgrades", years_passed=40, is_at_war="yes"), 0)
        self.assertGreater(weight(category="ship_upgrades", years_passed=40), 0)

    def test_plan_is_only_optional_focus_or_naval_goal(self):
        budgets, plans = self.generated()
        self.assertEqual(len({k for k in budgets}), 4)
        names = set()
        for plan in plans.values():
            for kind, _, row in plan:
                self.assertEqual(kind, "subplan")
                self.assertEqual(_get(row, "optional"), "yes")
                self.assertLessEqual({k for k, _, _ in row}, {"potential", "optional", "set_name", "focus", "naval_cap", "scaling"})
                name = _get(row, "set_name")
                self.assertNotIn(name, names)
                names.add(name)
            for year in (0, 10, 30, 45, 50):
                active = [_get(row, "set_name") for _, _, row in plan
                          if _allows(_get(row, "potential"), self.data | {"years_passed": year})]
                self.assertEqual(sum("_industry_" in n for n in active), 1)
                self.assertEqual(sum("_science_" in n for n in active), int(year < 45))
        for path in self.mod.rglob("*.txt"):
            self.assertNotRegex(path.read_text("utf8"), r"\b(?:is_ai|ai_weight|income|replace_path|add_resource|add_modifier|add_technology|set_country_flag|desired_min|desired_max)\b")
        self.assertEqual(len(names), 78)

    def test_schema_change_and_conflicts_fail_closed(self):
        src = self.game / "common/ai_budget/00_food_budget.txt"
        original = src.read_text("utf8")
        src.write_text(original.replace("can_be_upgraded", "other_field"), "utf8")
        with self.assertRaises(PolicyError):
            build_policy(self.game, self.mod)
        self.assertFalse(self.mod.exists())
        src.write_text(original, "utf8")
        info = build_policy(self.game, self.mod)
        self.assertEqual(info, build_policy(self.game, self.mod))
        existing = self.mod / info["files"][1]
        existing.write_text("local customizations", "utf8")
        with self.assertRaises(PolicyError):
            build_policy(self.game, self.mod)
        self.assertEqual(existing.read_text("utf8"), "local customizations")
        with self.assertRaises(PolicyError):
            build_policy(self.game, self.game / "mod")

    def test_linked_root_refused(self):
        other = self.root / "external"
        other.mkdir()
        try:
            self.mod.symlink_to(other, target_is_directory=True)
        except OSError:
            self.skipTest("this node does not permit symlink creation")
        with self.assertRaises(PolicyError):
            build_policy(self.game, self.mod)
        self.assertFalse(list(other.iterdir()))


if __name__ == "__main__":
    unittest.main()
