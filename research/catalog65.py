"""Compile numeric research rules from a user-supplied local installation. Keep the result private."""

import argparse
import json
import lzma
import re
from collections import Counter
from pathlib import Path


def clean(p):
    return re.sub(r"#[^\n]*", "", p.read_text(encoding="utf-8-sig", errors="replace"))


def entries(s):
    # Immediate assignments, preserving repeated keys, without bleeding from nested alternatives.
    pattern = re.compile(r'(?<!\S)([\w@.:-]+)\s*=\s*(\{|"(?:\\.|[^"\\])*"|[^\s{}]+)')
    cursor = 0
    while m := pattern.search(s, cursor):
        k, v = m.groups()
        cursor = m.end()
        if v != "{":
            yield k, v.strip('"')
            continue
        depth = 1
        for end in re.finditer(r'"(?:\\.|[^"\\])*"|[{}]', s[cursor:]):
            depth += (end[0] == "{") - (end[0] == "}")
            if not depth:
                break
        if depth:
            raise ValueError(f"unterminated {k}")
        yield k, s[cursor : cursor + end.start()]
        cursor += end.end()


def blocks(folder):
    for p in sorted(folder.glob("*.txt")):
        if "README" not in p.name and "documentation" not in p.name:
            yield from entries(clean(p))


def compile_bank(root):
    common = Path(root) / "common"
    vars = {k: v for k, v in blocks(common / "scripted_variables") if k.startswith("@")}

    def num(raw, default=0):
        try:
            return float(vars.get(raw, raw))
        except (ValueError, TypeError):
            return default

    def mods(text):
        return {k: num(v) for k, v in entries(text) if num(v)}

    nodes = {}
    for key, body in blocks(common / "traditions"):
        if not key.startswith("tr_"):
            continue
        fields = dict(entries(body))
        nodes[key] = dict(
            mod=mods(fields.get("modifier", "")),
            deps=re.findall(
                r'has_tradition\s*=\s*"?(tr_\w+)', fields.get("possible", "")
            ),
            swaps=sum(k == "tradition_swap" for k, _ in entries(body)),
        )
    branches = {}
    for key, body in blocks(common / "tradition_categories"):
        fields = dict(entries(body))
        if "adoption_bonus" not in fields:
            continue
        picks = re.findall(r"\btr_\w+", fields.get("traditions", ""))
        branch = [fields["adoption_bonus"], *picks, fields["finish_bonus"]]
        if not picks or "dummy" in key:
            continue
        branches[key.removeprefix("tradition_")] = branch
    tech = {}
    tier = {
        k: int(dict(entries(b)).get("previously_unlocked", 0))
        for k, b in blocks(common / "technology/tier")
        if k.isdigit()
    }
    for key, body in blocks(common / "technology"):
        if key.startswith("@"):
            vars[key] = body
        if not key.startswith("tech_"):
            continue
        f = dict(entries(body))
        area = f.get("area")
        if area not in ("physics", "society", "engineering"):
            continue
        req = f.get("prerequisites", "")
        anyof = [
            re.findall(r"\btech_\w+", x)
            for x in re.findall(r"\bOR\s*=\s*\{([^{}]*)\}", req)
        ]
        needed = [
            [x]
            for x in re.findall(
                r"\btech_\w+", re.sub(r"\bOR\s*=\s*\{[^{}]*\}", "", req)
            )
        ] + anyof
        weight = num(f.get("weight", "0"))
        wmod = dict(entries(f.get("weight_modifier", "")))
        weight *= num(wmod.get("factor", "1"), 1)
        cost = f.get("cost", "0")
        tech[key] = dict(
            area=["physics", "society", "engineering"].index(area),
            cost=int(num(dict(entries(cost)).get("factor", cost))),
            tier=int(num(f.get("tier"))),
            weight=round(weight, 4),
            req=needed,
            mod=mods(f.get("modifier", "")),
            context=bool(
                f.get("potential")
                or f.get("allow")
                or "modifier" in wmod
                or "factor" in cost
            ),
            start=f.get("start_tech") == "yes",
            repeat=f.get("levels") == "-1",
        )
    mega = {}
    for file, name, last in [
        ("01_dyson_sphere", "dyson_sphere", 5),
        ("06_matter_decompressor", "matter_decompressor", 4),
        ("03_think_tank", "think_tank", 3),
        ("07_strategic_coordination_center", "strategic_coordination_center", 3),
        ("11_mega_shipyard", "mega_shipyard", 3),
        ("08_mega_art_installation", "mega_art_installation", 3),
        ("09_interstellar_assembly", "interstellar_assembly", 3),
    ]:
        src = dict(entries(clean(common / "megastructures" / (file + ".txt"))))
        vars.update({k: v for k, v in src.items() if k.startswith("@")})
        stages = []
        for i in range(last + 1):
            body = src[name + "_" + str(i)]
            f = dict(entries(body))
            cost = Counter()
            output = Counter()
            for tag, part in entries(f["resources"]):
                if tag not in ("cost", "upkeep", "produces"):
                    continue
                values = dict(entries(part))
                if re.search(
                    r"country_uses_bio_ships\s*=\s*yes", values.get("trigger", "")
                ):
                    continue
                for k, val in mods(part).items():
                    if tag == "cost":
                        cost[k] += int(val)
                    else:
                        output[k] += int(val) * (-1 if tag == "upkeep" else 1)
            m = mods(f.get("country_modifier", ""))
            for k in [
                "starbase_shipyard_capacity_add",
                "starbase_shipyard_build_speed_mult",
                "all_technology_research_speed",
                "country_naval_cap_add",
                "diplo_weight_mult",
                "country_diplomatic_weight_mult",
                "country_unity_produces_mult",
                "country_edict_fund_add",
                "country_envoys_add",
            ]:
                if hit := re.search(r"\b" + k + r"\s*=\s*([@\w.-]+)", body):
                    m[k] = num(hit[1])
            stages.append(
                dict(
                    months=(int(num(f["build_time"])) + 29) // 30,
                    cost=dict(cost),
                    flow=dict(output),
                    mod=m,
                )
            )
        mega[name] = dict(
            tech=re.search(
                r"\btech_\w+", dict(entries(src[name + "_0"]))["prerequisites"]
            )[0],
            stages=stages,
        )
    return dict(nodes=nodes, branches=branches, tech=tech, tier=tier, mega=mega)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("game", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--initial", type=Path, help="JSON list of 16 lists of starting technology keys"
    )
    args = p.parse_args()
    bank = compile_bank(args.game)
    if args.initial:
        rows = json.loads(args.initial.read_bytes())
        if (
            not isinstance(rows, list)
            or len(rows) != 16
            or any(
                not isinstance(row, list)
                or any(not isinstance(k, str) or k not in bank["tech"] for k in row)
                for row in rows
            )
        ):
            raise ValueError("invalid starting technology lists")
        bank["initial"] = rows
    with args.out.open("xb") as f:
        f.write(lzma.compress(json.dumps(bank).encode()))
