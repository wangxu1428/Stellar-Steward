"""Log capability coverage and separate invasion casualties from ordinary wars."""

import torch

from .ablation63 import build
from .arsenal64 import NAMES, Calibrated
from .evolve63 import BASE, decide
from .production56 import S


@torch.inference_mode()
def pulse(seats, model, device="cuda", count=48):
    # Paired price response to threat. Only vary crisis strength and arrival.
    seeds = list(range(110000, 110000 + count))
    ix = torch.arange(count * 6, device=device)
    scales = ix.new_tensor([1, 5, 25])[ix % 3]
    arrival = torch.where(ix % 6 < 3, 40, 10)
    g, c, _ = build(
        seats,
        model,
        seeds,
        6,
        device,
        campaign=Calibrated,
        scale=scales,
        arrival=arrival,
    )
    genes = g.z.new_zeros((*g.z.shape, len(BASE)))
    for i in range(60):
        g.step(decide(g, c, genes))
        if i % 20 == 19:
            print(i + 1, int(g.error), flush=True)
    y = c.yard
    if (
        not torch.equal(c.turns, c.neural_calls)
        or int(g.error)
        or (y.crisis_losses > g.stats["loss"].flatten()).any()
    ):
        raise ValueError("unverified counts")
    rows = torch.stack(
        [
            ix // 6 + seeds[0],
            scales,
            arrival,
            g.result,
            c.broken,
            g.view(y.crisis_losses).sum(1),
            g.stats["loss"].sum(1),
            c.start,
            c.end,
        ],
        1,
    )
    return dict(
        fields="seed scale arrival end hubs invasion_losses total_losses start stop".split(),
        rows=rows.tolist(),
        hulls=NAMES,
        delivered=y.delivered.sum(0).tolist(),
        lost=y.lost.sum(0).tolist(),
        paid=(y.paid.sum(0) // S).tolist(),
        levels=[
            g.paths.peak[g.paths.route == j].bincount(minlength=5).tolist()
            for j in (1, 2, 3)
        ],
        physics=y.physics.bincount(minlength=6).tolist(),
        theses=y.theses.bincount(minlength=3).tolist(),
        maximum_points=[
            int((g.paths.points * (g.paths.route == j)).max()) for j in (1, 2, 3)
        ],
        outcomes=g.result.bincount(minlength=7).tolist(),
        blueprints=y.hull.bincount(minlength=5).tolist(),
        redispatched=int(y.committed.sum() // S),
        errors=int(g.error),
    )
