"""Build an additive native AI budgeting experiment from a local 4.6 data set.

Only applies to the country carrying sstlab_policy. No console inputs, grants,
orders, technology weights, defines or global replacements. The budget manager
decides whether to use these entries for a human-controlled country. Even when
used they adjust spending priorities, not a requirement to issue a ship order.
"""
from __future__ import annotations

import math
from pathlib import Path
import re
import stat


FLAG = "sstlab_policy"
_GATE = f"has_country_flag = {FLAG} is_country_type = default is_multiplayer = no"
_BUDGET = "common/ai_budget/zz_sstlab14_budget.txt"
_PLANS = "common/economic_plans/zz_sstlab14_plans.txt"
_TOKEN = re.compile(r'#[^\r\n]*|"[^"\\]*(?:\\.[^"\\]*)*"|[{}]|[<>!=]=?|[^\s{}"#<>=!]+')
_TIERS = ("basic", "intermediate", "advanced", "mature", "endgame", "beyond_endgame")
_STAGES = ((0, 10, ""), (10, 30, "intermediate_"), (30, None, "advanced_"))


class PolicyError(ValueError):
    """Source schema mismatch or unsafe output destination."""


def _tree(text):
    """Keep nested scopes intact. Never evaluate script or include raw lines."""
    stack = [[]]
    for match in _TOKEN.finditer(text):
        token = match[0]
        if token.startswith("#"):
            continue
        if token == "{":
            stack.append([])
        elif token == "}":
            if len(stack) == 1:
                raise PolicyError("unexpected closing brace")
            child = stack.pop()
            stack[-1].append(child)
        else:
            stack[-1].append(token)
    if len(stack) != 1:
        raise PolicyError("unclosed source scope")
    return stack[0]


def _values(tree, key):
    return [tree[i + 2] for i in range(len(tree) - 2) if tree[i] == key and tree[i+1] == "="]


def _one(tree, key):
    values = _values(tree, key)
    if len(values) != 1:
        raise PolicyError(f"expected one definition of {key}")
    return values[0]


def _positive(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        raise PolicyError("non-literal economic target")
    num = float(value)
    if not math.isfinite(num) or num <= 0:
        raise PolicyError("economic target must be positive")
    return num


def _read(path):
    if not path.is_file() or path.is_symlink():
        raise PolicyError("missing or linked game definition")
    return path.read_text(encoding="utf-8-sig")


def _eligibility(tree):
    # Fail closed if a patch adds an unfamiliar eligibility condition. The
    # permitted clauses are small predicates, not a copy of the native entry.
    if not isinstance(tree, list) or not tree or len(tree) % 3:
        raise PolicyError("unexpected budget potential")
    clauses = []
    for i in range(0, len(tree), 3):
        name, op, arg = tree[i:i+3]
        if op != "=" or not isinstance(name, str):
            raise PolicyError("unexpected budget operator")
        if name in ("OR", "AND", "any_owned_fleet", "controller"):
            val = "{ " + _eligibility(arg) + " }"
        elif name in ("always", "uses_fauna_ship_sizes", "country_uses_bio_ships",
                      "is_at_war", "can_be_upgraded") and arg in ("yes", "no"):
            val = arg
        elif name == "is_same_value" and arg == "root":
            val = arg
        else:
            raise PolicyError("unrecognised budget predicate")
        clauses.append(f"{name} = {val}")
    return " ".join(clauses)


def _sources(common):
    entries = {}
    for resource, filename in (("alloys", "01_alloys_budget.txt"), ("food", "00_food_budget.txt")):
        root = _tree(_read(common / "ai_budget" / filename))
        for category in ("ships", "ship_upgrades"):
            key = resource + "_expenditure_" + category
            obj = _one(root, key)
            if [_one(obj, k) for k in ("type", "resource", "category")] != ["expenditure", resource, category]:
                raise PolicyError("budget identity changed")
            potential = _eligibility(_one(obj, "potential"))
            if resource == "food" and "country_uses_bio_ships = yes" not in potential:
                raise PolicyError("missing bioship eligibility")
            if category == "ship_upgrades" and not all(k in potential for k in (
                    "is_at_war = no", "can_be_upgraded = yes", "is_same_value = root")):
                raise PolicyError("upgrade prerequisites changed")
            weights = _one(obj, "weight")
            factor = 1
            if resource == "alloys":
                bio = [m for m in _values(weights, "modifier") if _values(m, "country_uses_bio_ships") == ["yes"]]
                if len(bio) != 1:
                    raise PolicyError("missing or ambiguous bioship alloy adjustment")
                factor = _positive(_one(bio[0], "factor"))
            entries[resource, category] = (potential, _positive(_one(weights, "weight")), factor)
    plans = []
    for path in sorted((common / "economic_plans").glob("*.txt")):
        root = _tree(_read(path))
        for tier in _TIERS:
            key = tier + "_economy_plan"
            if _values(root, key):
                _positive(_one(_one(_one(root, key), "ai_weight"), "weight"))
                plans.append(key)
    if len(plans) != len(_TIERS) or len(set(plans)) != len(_TIERS):
        raise PolicyError("missing or duplicate native economic tiers")
    targets = {}
    for path in sorted((common / "scripted_variables").glob("*.txt")):
        text = _read(path)
        for key, val in re.findall(r"(?m)^[ \t]*@economic_plan_([a-z0-9_]+)_target[ \t]*=[ \t]*([^\s#]+)", text):
            if key in targets:
                raise PolicyError("ambiguous native target")
            targets[key] = val
    return entries, plans, targets


def _net(resource, op=">="):
    return f"resource_income_compare = {{ resource = {resource} value {op} 0 }}"


def _safe():
    return " ".join((_net("energy"), _net("minerals"),
                     "OR = { country_uses_consumer_goods = no " + _net("consumer_goods") + " }",
                     "OR = { country_uses_food = no " + _net("food") + " }"))


def _budget(entries):
    # The multipliers below are experimental policy choices. Native weights
    # are relative shares. No desired_min duplicates an existing reserve.
    rows = []
    for (resource, category), (potential, base, bio) in entries.items():
        conditions = [_GATE, potential, _safe(), _net(resource, ">")]
        factors = []
        if bio != 1:
            factors.append(f"modifier = {{ factor = {bio:g} country_uses_bio_ships = yes }}")
        if category == "ships":
            conditions.append(
                "OR = { "
                "AND = { years_passed >= 5 used_naval_capacity_percent < 0.60 } "
                "AND = { years_passed >= 20 used_naval_capacity_percent < 0.85 } "
                "AND = { OR = { years_passed >= 35 is_at_war = yes } used_naval_capacity_percent < 1 } }")
            for year, factor in ((20, 2), (35, 2), (45, 1.5)):
                factors.append(f"modifier = {{ factor = {factor:g} years_passed >= {year} }}")
        else:
            conditions.append("OR = { years_passed >= 35 used_naval_capacity_percent >= 0.75 }")
        rows.append(f"""sstlab14_{resource}_{category} = {{
    resource = {resource}
    type = expenditure
    category = {category}
    potential = {{ {' '.join(conditions)} }}
    weight = {{ weight = {base:g} {' '.join(factors)} }}
}}""")
    return "\n\n".join(rows) + "\n"


def _economy(plans, targets):
    def target(key):
        if key not in targets:
            raise PolicyError("missing economic target: " + key)
        return f"{_positive(targets[key]):g}"

    def sub(name, gate, goal):
        return (f'    subplan = {{ set_name = "sstlab14_{plan}_{name}" optional = yes '
                f'potential = {{ {_GATE} {gate} }} {goal} }}')

    output = []
    count = 0
    for plan in plans:
        rows = [
            sub("basics", "is_nomadic = no",
                f"focus = {{ energy = {target('energy')} minerals = {target('mineral')} }}"),
            sub("consumer", "country_uses_consumer_goods = yes",
                f"focus = {{ consumer_goods = {target('consumer_goods')} }}"),
            sub("food", "country_uses_food = yes country_uses_bio_ships = no uses_fauna_ship_sizes = no",
                f"focus = {{ food = {target('food')} }}"),
            sub("navy", f"years_passed >= 10 used_naval_capacity_percent >= 0.70 {_safe()}",
                "scaling = yes naval_cap = " + target(plan.removesuffix("_economy_plan") + "_naval_cap"
                                                     if plan != "basic_economy_plan" else "naval_cap")),
        ]
        for start, stop, prefix in _STAGES:
            years = f"years_passed >= {start}" + (f" years_passed < {stop}" if stop else "")
            healthy = years + " " + _safe()
            rows.append(sub(f"industry_{start}", healthy,
                            "focus = { alloys = " + target(prefix + "alloy") + " }"))
            food = target(prefix + "bioship_food" if prefix else "bio_ships_empire_food")
            rows.append(sub(f"living_{start}", years + " OR = { country_uses_bio_ships = yes uses_fauna_ship_sizes = yes }",
                            "focus = { food = " + food + " }"))
            science = target(prefix + "research")
            goals = " ".join(f"{k}_research = {science}" for k in ("physics", "society", "engineering"))
            # The final five years drop the *extra* research focus. Native
            # research, existing plans and normal technology choice continue.
            rows.append(sub(f"science_{start}", healthy + " years_passed < 45 is_at_war = no",
                            "focus = { " + goals + " }"))
        count += len(rows)
        output.append(plan + " = {\n" + "\n".join(rows) + "\n}")
    return "\n\n".join(output) + "\n", count


def build_policy(game: Path, modroot: Path) -> dict:
    """Write only two uniquely named additive fragments in a private test mod."""
    game = Path(game).resolve(strict=True)
    raw = Path(modroot).absolute()
    for component in (*reversed(raw.parents), raw):
        try:
            info = component.lstat()
        except FileNotFoundError:
            break
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise PolicyError("linked experimental mod root")
    root = Path(modroot).resolve()
    if root == game or game in root.parents or root in game.parents:
        raise PolicyError("game installation and experimental mod must be separate")
    entries, plans, targets = _sources(game / "common")
    economy, count = _economy(plans, targets)
    files = {_BUDGET: _budget(entries), _PLANS: economy}
    for name, body in files.items():
        path = root / name
        if not path.resolve().is_relative_to(root) or path.is_symlink():
            raise PolicyError("linked or escaping output")
        if path.exists() and _read(path) != body:
            raise PolicyError("refusing to replace a different existing file")
    for name, body in files.items():
        path = root / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8", newline="\n") as f:
                f.write(body)
    return dict(enabled=True, flag=FLAG, files=list(files), scope="flagged_country_only",
                budget_count=len(entries), plans=plans, subplan_count=count,
                weights={f"{r}_{c}": weight for (r, c), (_, weight, _) in entries.items()},
                schedule=[5, 20, 35, 45], combat_year=2250,
                limits=["native_ai_advisory_only", "human_ai_budget_use_unverified",
                        "no_orders_or_bonus_changes", "base_2200_start"])
