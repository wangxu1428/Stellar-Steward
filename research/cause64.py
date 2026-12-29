"""Matched opening interventions. Preserve identities and the starting budget identity."""

import copy

import torch

from .ablation63 import build
from .env60 import Economy
from .evolve63 import BASE, decide
from .objectives63 import Bounded

PAIRS = ((2, 7), (5, 6), (9, 8))
CHANNELS = {
    "lab_mineral": [1],
    "lab_energy": [0],
    "research_only": [8, 9, 10],
    "lab_upkeep": [3],
    "lab_secondary": [0, 1],
    "mine_lab": [1],
}
GROUPS = {
    "base": (),
    "energy": (0,),
    "minerals": (1,),
    "food": (2,),
    "goods": (3,),
    "alloys": (4,),
    "science": (5,),
    "unity": (6,),
    "trade": (7, 15),
    "people": (8, 9, 10),
    "fixed": (11, 12, 13, 14, 16, 17),
    "payroll": tuple(range(11)),
    "benefits": (),
    "all": (),
}


def exchange(seats, label):
    if len(seats) != 16 or (label not in GROUPS and label not in CHANNELS):
        raise ValueError("invalid study")
    out = copy.deepcopy(seats)
    for a, b in PAIRS:
        for i, j in ((a, b), (b, a)):
            x, y = out[i], seats[j]
            if label == "all":
                out[i] = copy.deepcopy(y)
                continue
            if label == "benefits":
                for key in ("stock", "bonus", "doctrine", "market", "conversion"):
                    x[key] = copy.deepcopy(y[key])
            for side in range(2):
                for k in GROUPS.get(label, (1, 5) if label == "mine_lab" else (5,)):
                    numer = x["initial"][k + 5] if k < 10 else 1
                    denom = y["initial"][k + 5] if k < 10 else 1
                    if numer * denom and label in CHANNELS:
                        for q in CHANNELS[label]:
                            x["cash"][side][k][q] = (
                                y["cash"][side][k][q] * numer // denom
                            )
                    elif numer * denom:
                        x["cash"][side][k] = [
                            v * numer // denom for v in y["cash"][side][k]
                        ]
            x["net"] = [
                sum(z[q] for z in x["cash"][0]) - sum(z[q] for z in x["cash"][1])
                for q in range(11)
            ]
    return out


def frame(g):
    s = g.e.s
    levels = s.tech_level
    tech = g.view((2200 * levels + 275 * levels * (levels - 1)).sum(1)) // 100
    return torch.stack(
        (
            g.score,
            tech,
            g.view(s.population),
            g.view(s.worlds),
            g.stats["short"],
            g.stats["aid"],
            g.stats["loss"],
            g.view(s.ships),
            g.view(s.jobs)[:, :, 5],
            g.view(s.finished),
            g.view(s.picks),
        ),
        2,
    )


@torch.inference_mode()
def study(seats, model, device="cuda", count=48, channels=False):
    arms = ["base", *CHANNELS] if channels else list(GROUPS)
    seeds = list(range(110000, 110000 + count))
    case = torch.arange(count * len(arms), device=device) // len(arms)
    scale = case.new_tensor([1, 5, 25])[(case + case // 16) % 3]
    g, c, _ = build(
        seats,
        model,
        seeds,
        len(arms),
        device,
        scale=scale,
        arrival=torch.where((case + case // 16) % 2 == 0, 40, 10),
        campaign=Bounded,
    )
    goals = [
        ("development", "research", "security", "development")[i]
        for i in c.objective.flatten().tolist()
    ]
    group = [x for key in arms for x in exchange(seats, key)]
    g.e = Economy(group * count, goals, months=240, interval=12, device=device)
    g.e.months = 3600
    g.e.f.market.fill_(True)
    g.starting = g.view(g.e.b.military).clone()
    genes = g.z.new_zeros((*g.z.shape, len(BASE)))
    marks = {}
    for i in range(60):
        g.step(decide(g, c, genes))
        if i in (3, 9, 19, 39, 59):
            marks[2205 + 5 * i] = (
                frame(g).reshape(count, len(arms), 16, -1).sum(0).tolist()
            )
            print(i + 1, int(g.error), flush=True)
    winners = torch.where(g.winners.sum(1) == 1, g.winners.long().argmax(1), -1)
    return dict(
        arms=arms,
        seeds=seeds,
        winners=winners.reshape(count, -1).tolist(),
        marks=marks,
        fields="score tech population worlds shortage aid losses ships scientists sites picks".split(),
        errors=int(g.error),
    )
