"""Compare matched snapshot proxies under both sets of rules."""

import torch

from .ablation63 import build
from .rules63 import Scenario


@torch.inference_mode()
def measure(seats, model, device="cuda", campaign=Scenario):
    seeds = list(range(1437, 1461))
    ix = torch.arange(4 * len(seeds), device=device)
    scale = ix.new_tensor([1, 5, 25])[ix // 4 % 3]
    arrival = torch.where(ix % 4 < 2, 40, 10)
    g, c, _ = build(
        seats, model, seeds, 4, device, scale=scale, arrival=arrival, campaign=campaign
    )
    g.dlc = g.dlc & (ix % 2 == 0)[:, None, None]
    markers = []
    for t in range(60):
        orders = c.plan(g)
        g.step(orders)
        if t in (9, 19, 29):
            active = g.result == 0
            markers.append(
                dict(
                    t=t,
                    active=int(active.sum()),
                    programs=int(((c.path > 0) & active[:, None]).sum()),
                    crisis_perks=int(((g.paths.route > 0) & active[:, None]).sum()),
                )
            )
        if t % 20 == 19:
            print(t + 1, int((g.result > 0).sum()))
    stats = torch.stack(
        (
            g.result,
            g.ended,
            c.start,
            c.end,
            c.broken,
            c.contact.blocks,
            c.contact.pact_steps,
            c.contact.war_steps,
            c.contact.pair_steps,
            (g.paths.route == 3).sum(1),
            ((g.paths.route == 3) & (g.paths.peak == 4)).sum(1),
            g.paths.points.masked_fill(g.paths.route != 3, 0).amax(1),
            g.winners.sum(1),
            (g.paths.route * g.winners).sum(1),
            scale,
            arrival,
        ),
        1,
    ).tolist()
    fields = "end turn start stop broken blocked pacts wars pairs beasts gated best winners route scale arrival".split()
    return dict(
        violations=int(g.error),
        rows=[
            dict(zip(fields, row, strict=True), seed=seeds[i // 4], special=i % 2 == 0)
            for i, row in enumerate(stats)
        ],
        markers=markers,
        income=g.paths.sources.sum((0, 1)).tolist(),
    )
