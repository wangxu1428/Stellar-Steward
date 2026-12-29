"""Train the unboosted seat by comparing complete runs against frozen rivals."""

import argparse
import json
import lzma
from pathlib import Path
from statistics import mean

import torch

from .advisor60 import restore
from .challenge66 import BASE, play
from .opponents66 import select
from .production56 import S
from .verdict66 import compare

# opening, transition, emergency, first pivot, aggression, pacts, route, crisis deployment
OPTIONS = [
    BASE,
    [9, 4, 5, 1, 1, 2, 1, 1],
    [6, 4, 4, 1, 2, 2, 3, 0],
    [8, 8, 8, 1, 1, 2, 4, 1],
    [4, 4, 4, 2, 1, 2, 1, 2],
    [6, 4, 5, 0, 2, 2, 1, 2],
    [3, 5, 5, 2, 3, 2, 2, 1],
    [9, 4, 4, 0, 1, 2, 0, 1],
    [6, 8, 8, 1, 1, 2, 4, 1],
    [1, 4, 5, 2, 2, 2, 0, 0],
    [3, 4, 3, 1, 1, 2, 1, 1],
    [7, 7, 7, 0, 1, 2, 1, 1],
]


def reactive(options):
    """Use the current player's stock, warning and combat state. Never inspect future outcomes."""

    def decide(x, turn, arm):
        cards = arm.new_tensor(options)[arm]
        active = cards.any(1)
        own = x["stock"][:, 0]
        route = x["route"][:, 0]
        danger = x["war"][:, 0].any(1)
        hatch = (route == 3) & (x["stage"][:, 0] < 2)
        fleet = x["fleet"][:, 0]
        alarm = x["threat"][:, 1:].any(1)
        crisis = x["crisis"] > 0
        # -2 inherits. Preserve defenders, save for hatching, react to shortages.
        keep = arm * 0 - 2
        industry = torch.where(hatch & ~danger, 7, keep)
        industry = torch.where(danger & (own[:, 4] < 300 * S), 2, industry)
        industry = torch.where((own[:, 0] < 30 * S) | (own[:, 1] < 30 * S), 6, industry)
        field = torch.where(danger | alarm | crisis, 2, 1)
        commit = torch.where(danger | (fleet < 40), 10, torch.where(crisis, 85, keep))
        changes = dict(industry=industry, field=field, commit=commit, offer=arm * 0 + 1)
        return {key: torch.where(active, v, keep) for key, v in changes.items()}

    return decide


def outcome(r):
    if r["code"] == 6:
        return "tie"
    if r["code"] == 4:
        return "unresolved"
    if r["victor"] != 0:
        return "lost"
    return {1: "score", 2: "solo", 5: "special"}[r["code"]]


def summary(rows, idx):
    selected = [r for r in rows if r["arm"] == idx]
    wins = sum(r["victor"] == 0 for r in selected)
    return dict(
        n=len(selected),
        wins=wins,
        alive=sum(r["alive"] for r in selected),
        gap=round(mean(r["gap"] for r in selected), 1),
        special=sum(outcome(r) == "special" for r in selected),
    )


def choose(rows, options):
    results = [summary(rows, i) for i in range(len(options))]
    if not all(s["n"] == results[0]["n"] for s in results):
        raise ValueError("unbalanced training")
    # Exploratory fallback only. Survival and score gaps never count as wins.
    best = max(
        range(len(options)),
        key=lambda i: tuple(results[i][k] for k in ("wins", "alive", "gap")),
    )
    return dict(index=best, champion=options[best], results=results)


def matched(rows):
    groups = [{r["seed"]: outcome(r) for r in rows if r["arm"] == i} for i in (0, 1)]
    if len(rows) != 2 * len(groups[0]) or len(groups[0]) != len(groups[1]):
        raise ValueError("duplicated or unpaired seed")
    return compare(*groups)


def run(
    inputs,
    model,
    bank,
    pool,
    role,
    count=12,
    *,
    champion=None,
    device="cuda",
    player=0,
    scale=1,
    arrival=40,
):
    if count < 1:
        raise ValueError("empty panel")
    if role == "train":
        if champion is not None or count > 1000:
            raise ValueError("invalid development split")
        options = OPTIONS
        start = 130000
    elif role == "test" and champion in OPTIONS:
        options = [BASE, champion]
        start = 140000
    else:
        raise ValueError("need a frozen candidate for evaluation")
    rows = play(
        inputs,
        model,
        bank,
        list(range(start, start + count)),
        pool,
        options,
        player=player,
        scale=scale,
        arrival=arrival,
        device=device,
        controller=reactive(options),
    )
    stats = (
        choose(rows, options)
        if role == "train"
        else dict(
            comparison=matched(rows), results=[summary(rows, i) for i in range(2)]
        )
    )
    return dict(
        pool=pool, player=player, options=options, role=role, rows=rows, **stats
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("role", choices=["train", "test"])
    for name in ["openings", "rules", "model", "history", "out"]:
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--frozen", type=Path)
    p.add_argument("--count", type=int, default=12)
    p.add_argument("--player", type=int, choices=[0, 11, 12, 13, 14, 15], default=0)
    p.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    a = p.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    history = json.loads(a.history.read_bytes())["history"]
    pool = select(history)
    if a.device == "cuda":
        torch.cuda.set_per_process_memory_fraction(0.035)
    opening = json.loads(lzma.decompress(a.openings.read_bytes()))
    bank = json.loads(lzma.decompress(a.rules.read_bytes()))
    champion = None
    if a.frozen:
        saved = json.loads(a.frozen.read_bytes())
        if saved["role"] != "train" or saved["pool"] != pool:
            raise ValueError("different opponents")
        champion = saved["champion"]
    result = run(
        opening["main"]["empires"] + opening["second"]["empires"],
        restore(a.model, a.device),
        bank,
        pool,
        a.role,
        a.count,
        champion=champion,
        device=a.device,
        player=a.player,
    )
    with a.out.open("x") as f:
        json.dump(result, f, allow_nan=False)


if __name__ == "__main__":
    main()
