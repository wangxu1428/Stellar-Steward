"""Matched exposure across homogeneous economies, independent of mixed-roster standings."""

import torch

from .congress62 import assign
from .cross64 import ECON, PIVOT
from .evolve63 import BASE, decide
from .objectives63 import Bounded
from .world61 import Galaxy


@torch.inference_mode()
def mirrors(seats, model, device="cuda", *, campaign=Bounded, count=16, offset=212000):
    if len(seats) != 16 or count % 16 or count <= 0:
        raise ValueError("rotate through all seats")
    variants = [BASE, ECON, PIVOT]
    width = len(variants)
    idx = torch.arange(16 * count * width, device=device)
    case = idx // width
    slot = case % count % 16
    arm = idx % width
    rosters = [[x] * 16 for x in seats for _ in range(count)]
    seeds = [offset + i for _ in seats for i in range(count)]
    layouts = idx.new_tensor(
        [assign(group, z) for group, z in zip(rosters, seeds, strict=True)]
    )[case]
    style, obj, pref = layouts.unbind(-1)
    hive = idx.new_tensor([x["authority"] == "auth_hive_mind" for x in seats]).bool()[
        case // count, None
    ]
    excluded = idx.new_tensor(
        [x["origin"] in ("origin_slavers", "origin_endbringers") for x in seats]
    ).bool()[case // count, None]
    goals = [
        ("development", "research", "security", "development")[i]
        for i in obj.flatten().tolist()
    ]
    profile = dict(bio=pref == 1, peaceful=style == 0, enabled=True, excluded=excluded)
    g = Galaxy(
        seats,
        [z for z in seeds for _ in variants],
        rosters=[x for x in rosters for _ in variants],
        goals=goals,
        arrival=60,
        scale=idx.new_tensor([1, 5, 25])[case % count % 3],
        device=device,
        profiles=profile,
    )
    c = campaign(
        g, obj, style, pref, hive, torch.where(case % 2 == 0, 40, 10), idx >= 0, model
    )
    genes = (
        idx.new_tensor(variants)[arm, None, :]
        * (torch.arange(16, device=device) == slot[:, None])[..., None]
    )
    for _ in range(60):
        g.step(decide(g, c, genes))
    if (
        int(g.error)
        or not (g.result > 0).all()
        or not torch.equal(c.turns, c.neural_calls)
    ):
        raise RuntimeError("invalid panel")
    won = g.winners[idx, slot] & (g.winners.sum(1) == 1)
    info = torch.stack(
        [
            case // count,
            case % count + offset,
            slot,
            arm,
            won,
            g.result,
            g.score[idx, slot],
            g.stats["loss"][idx, slot],
            g.stats["short"][idx, slot],
            g.alive[idx, slot],
            g.paths.route[idx, slot],
        ],
        1,
    )
    return dict(
        fields="profile seed seat arm won end score losses shortage alive route".split(),
        rows=info.tolist(),
        worlds=g.batch,
        errors=int(g.error),
    )
