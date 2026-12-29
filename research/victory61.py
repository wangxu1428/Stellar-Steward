"""Verify recorded milestones using only fields also observed at scoring time."""

import argparse
import csv
import json
import re
from itertools import combinations
from pathlib import Path


def visible(economy, technology, systems, worlds):
    return economy + technology * 0.25 + systems * 10 + worlds * 50


def verify(game):
    """Stop if the installed rules don't match this particular experiment."""
    base = Path(game) / "common"

    def read(relative):
        return (base / relative).read_text(encoding="utf-8-sig")

    def values(body, key):
        return [
            float(x) for x in re.findall(r"(?m)^\s*" + key + r"\s*=\s*([0-9.]+)", body)
        ]

    defines = read("defines/00_defines.txt")
    levels = read("crisis_levels/00_crisis_levels.txt")
    targets = dict(
        ECONOMIC_POWER=1,
        TECH_POWER=0.25,
        SYSTEMS=10,
        PLANETS=50,
        POPS=0.02,
        MILITARY_POWER=0,
        FEDERATION_MEMBERS=0.1,
        CRISIS_KILLS=10,
    )
    checked = {}
    for key, val in targets.items():
        checked[key] = values(defines, "SCORE_" + key)
        if checked[key] != [val]:
            raise ValueError("unverified score coefficient " + key)
    for name in ("crisis", "crisis_cosmogenesis", "crisis_behemoth"):
        checked[name] = []
        for i in range(2, 6):
            body = levels.split(name + "_level_" + str(i) + " = {", 1)[1].split(
                "\n}", 1
            )[0]
            checked[name].extend(values(body, "required_crisis_currency"))
    for path, cost in (
        ("12_crisis_sphere", "sr_dark_matter"),
        ("21_behemoth_egg", "food"),
        ("16_cosmogenesis_needle", "advanced_logic"),
    ):
        txt = read(f"megastructures/{path}.txt")
        checked[path] = values(txt, cost)[: 5 if path.startswith("12") else 2]
        checked[path + "_days"] = values(txt, "build_time")[:2]
    return checked


def replay(path):
    dates = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            y = int(row["year"])
            if row["empire"] in dates.setdefault(y, {}):
                raise ValueError("duplicate milestone")
            econ, tech, land, worlds, military, score = [
                float(row[k])
                for k in (
                    "economy_power",
                    "tech_power",
                    "systems",
                    "planets",
                    "military_power",
                    "victory_score",
                )
            ]
            dates[y][row["empire"]] = (
                score,
                visible(econ, tech, land, worlds),
                military,
            )
    parts = {}
    for label, years in [
        ("early", [y for y in dates if y <= 2325]),
        ("late", [y for y in dates if y > 2325]),
    ]:
        frames = [list(dates[y].values()) for y in years]
        rows = sum(frames, [])
        pairs = [
            (a, b)
            for frame in frames
            for a, b in combinations(frame, 2)
            if a[0] != b[0]
        ]
        if not pairs:
            raise ValueError("need comparable scores in both periods")
        out = dict(
            years=sorted(years),
            rows=len(rows),
            pairs=len(pairs),
            partial_score_mae=sum(abs(a - b) for a, b, _ in rows) / len(rows),
        )
        for i, key in enumerate(("visible", "fleet_only"), 1):
            out[key] = sum((a[0] - b[0]) * (a[i] - b[i]) > 0 for a, b in pairs)
            out[key + "_first"] = sum(
                max(frame, key=lambda x: x[i])[0] == max(frame)[0] for frame in frames
            )
        parts[label] = out
    return parts


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("milestones")
    p.add_argument("--game")
    args = p.parse_args()
    print(
        json.dumps(
            dict(
                milestones=replay(args.milestones),
                rules=verify(args.game) if args.game else None,
            ),
            indent=2,
        )
    )
