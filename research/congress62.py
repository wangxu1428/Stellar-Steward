"""All-seat advisory crossover. Actual economic snapshots, synthetic shared universe."""

import argparse
import json
import lzma
import random
import time
from pathlib import Path

import torch

from .advisor60 import restore
from .council62 import OBJECTIVES, PATHS, SCENARIOS, Campaign
from .industrial56 import S
from .paths61 import NAMES
from .tactics61 import TYPES
from .world61 import ENDS, Galaxy


def assign(seats, seed):
    """Balance style x goal inside a 16-seat game, shuffle programs independently."""
    rng = random.Random(seed)
    jobs = [(i % 4, (i // 4 + i) % 4) for i in range(len(seats))]
    rng.shuffle(jobs)
    programs = [0] * len(seats)
    for hive in (True, False):
        ids = [
            i
            for i, s in enumerate(seats)
            if (s["authority"] == "auth_hive_mind") == hive
        ]
        rng.shuffle(ids)
        options = [1, 2] if hive else [1, 2, 3, 4]
        rng.shuffle(options)
        for j, i in enumerate(ids):
            programs[i] = options[j % len(options)]
    return [(style, goal, p) for (style, goal), p in zip(jobs, programs, strict=True)]


@torch.inference_mode()
def congress(seats, model, *, seeds=12, seed=1437, device="cpu", turns=60):
    if seeds < 1 or len(seats) < 4:
        raise ValueError("need at least four competitors and one layout")
    n = len(seats)
    width = 2 * len(SCENARIOS)
    index = torch.arange(seeds * width, device=device)
    layout = index // width
    case = index // 2 % len(SCENARIOS)
    assisted = index % 2 == 1
    lineups = index.new_tensor([assign(seats, seed + i) for i in range(seeds)])
    style, objective, pref = lineups[layout].unbind(-1)
    hive = torch.tensor(
        [s["authority"] == "auth_hive_mind" for s in seats], device=device
    )[None, :]
    # Synthetic program flags, kept fixed between assisted and control rows.
    profiles = dict(
        enabled=(case < 2)[:, None, None],
        bio=(pref == 1),
        peaceful=(style == 0),
        excluded=torch.tensor(
            [s["origin"] in ("origin_slavers", "origin_endbringers") for s in seats],
            device=device,
        ),
    )
    goals = [
        ("development", "research", "security", "development")[i]
        for i in objective.flatten().tolist()
    ]
    scales = index.new_tensor([1, 5, 25])[layout % 3]
    arrival = torch.where((case == 0) | (case == 3), 40, 10)
    g = Galaxy(
        seats,
        [seed + i // width for i in range(len(index))],
        device=device,
        turns=turns,
        profiles=profiles,
        scale=scales,
        arrival=60,
        goals=goals,
    )
    c = Campaign(g, objective, style, pref, hive, arrival, assisted, model)
    start = time.perf_counter()
    log = []
    for t in range(turns):
        plan = c.plan(g)
        g.step(plan)
        log.append(
            torch.stack(
                (
                    g.land,
                    g.score,
                    g.paths.stage,
                    g.paths.route,
                    c.path,
                    plan["industry"],
                    g.alive.long(),
                ),
                -1,
            )
        )
        if (t + 1) % 10 == 0:
            print(
                "through",
                2200 + (t + 1) * 5,
                "terminal",
                int((g.result > 0).sum()),
                flush=True,
            )
        if (g.result > 0).all():
            break
    elapsed = time.perf_counter() - start
    expected = c.turns * assisted[:, None]
    if not (
        torch.equal(expected, c.consulted)
        and torch.equal(expected, c.neural_calls)
        and torch.equal(c.counts.sum(2), c.turns)
    ):
        raise RuntimeError("advice or action coverage")
    if ((c.end > 0) != (c.broken == 5)).any() or not (g.result > 0).all():
        raise RuntimeError("incomplete closure")
    timeline = torch.stack(log).cpu()
    report = []
    for i in range(len(index)):
        winners = torch.where(g.winners[i])[0].tolist()
        reason = ENDS[int(g.result[i])]
        if reason == "special":
            reason = NAMES[int(g.paths.route[i, winners[0]])]
        terminal = int(g.ended[i])
        play = timeline[:terminal, i]
        report.append(
            dict(
                seed=seed + i // width,
                scenario=SCENARIOS[int(case[i])],
                assisted=bool(assisted[i]),
                year=2200 + 5 * terminal,
                ending=reason,
                winners=winners,
                scale=int(scales[i]),
                arrival=int(c.start[i]),
                repelled=int(c.end[i]),
                cleared=int(c.broken[i]),
                engagements=int(c.rally[i]),
                volume=int(g.volume[i]),
                food_volume=int(g.food_volume[i]),
                objectives=objective[i].tolist(),
                style=style[i].tolist(),
                preferred=pref[i].tolist(),
                ascension=c.path[i].tolist(),
                unity_spent=(c.paid[i] // S).tolist(),
                routes=g.paths.route[i].tolist(),
                active=c.turns[i].tolist(),
                calls=c.neural_calls[i].tolist(),
                changes=c.changes[i].tolist(),
                actions=c.counts[i].tolist(),
                scores=g.score[i].tolist(),
                survivors=int(g.alive[i].sum()),
                contribution=g.stats["aid"][i].tolist(),
                losses=g.stats["loss"][i].tolist(),
                attacks=g.stats["attacks"][i].tolist(),
                milestones={
                    str(2200 + 5 * (t + 1)): play[t].tolist()
                    for t in range(terminal)
                    if (t + 1) % 10 == 0 or t == terminal - 1
                },
            )
        )
    return dict(
        rows=len(report),
        seats=n,
        seconds=elapsed,
        violations=int(g.error),
        objective_names=OBJECTIVES,
        style_names=TYPES,
        path_names=PATHS,
        roster=[(s["authority"], s["origin"]) for s in seats],
        milestone_columns=[
            "land",
            "score",
            "stage",
            "route",
            "path",
            "industry",
            "alive",
        ],
        records=report,
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--openings", type=Path)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--device", choices=("cuda", "cpu"), default="cpu")
    p.add_argument("--seeds", type=int, default=12)
    p.add_argument("--seed", type=int, default=1437)
    p.add_argument("--turns", type=int, default=60)
    a = p.parse_args()
    if a.out.exists():
        raise ValueError("fresh file required")
    if a.device == "cuda":
        torch.cuda.set_per_process_memory_fraction(0.035)
    if a.openings:
        d = json.loads(lzma.decompress(a.openings.read_bytes()))
    else:
        from .train60 import demo

        d = demo()
    seats = d["main"]["empires"] + d["second"]["empires"]
    result = congress(
        seats,
        restore(a.model, a.device),
        seeds=a.seeds,
        seed=a.seed,
        device=a.device,
        turns=a.turns,
    )
    with a.out.open("x") as f:
        json.dump(result, f, allow_nan=False)
    print("DONE", result["rows"], result["seconds"], result["violations"])


if __name__ == "__main__":
    main()
