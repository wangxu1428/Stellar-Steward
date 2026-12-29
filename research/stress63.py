"""Independent mixed-rival test, blocking position and opening advantages."""

import torch

from .ablation63 import build
from .evolve63 import BASE, decide
from .objectives63 import Bounded
from .paired63 import compare


@torch.inference_mode()
def stress(seats, model, elite, device="cuda", offset=110000, blocks=8):
    seeds = list(range(offset, offset + 16 * blocks))
    index = torch.arange(4 * len(seeds), device=device)
    case = index // 4
    arm = index % 4
    seat = case % 16
    level = index.new_tensor([1, 5, 25])[(case + case // 16) % 3]
    g, c, _ = build(
        seats,
        model,
        seeds,
        4,
        device,
        campaign=Bounded,
        scale=level,
        arrival=torch.where((case + case // 16) % 2 == 0, 40, 10),
    )
    g.dlc = g.dlc & (arm < 2)[:, None, None]
    gene = index.new_tensor([BASE, elite])[arm % 2]
    focus = torch.arange(16, device=device) == seat[:, None]
    genes = focus[..., None] * gene[:, None, :]
    changes = g.hazard.clone()
    for _ in range(60):
        orders = decide(g, c, genes)
        # Count distinct actions at the focal seat on comparable state histories.
        active = g.result == 0
        moved = torch.stack([a[index, seat] for a in orders.values()], 1)
        changes += (
            (moved[::2] != moved[1::2]).any(1) & active[::2] & active[1::2]
        ).repeat_interleave(2)
        g.step(orders)
    if (
        int(g.error)
        or not (g.result > 0).all()
        or not torch.equal(c.turns, c.neural_calls)
    ):
        raise RuntimeError("unverified mixed panel")
    win = g.winners[index, seat] & (g.winners.sum(1) == 1)
    signals = torch.stack(
        [
            case + offset,
            seat,
            arm,
            level,
            g.result,
            win,
            torch.where(g.winners.sum(1) == 1, g.winners.long().argmax(1), -1),
            changes,
            g.stats["attacks"][index, seat],
            g.stats["loss"][index, seat],
            g.score[index, seat],
            c.broken,
            c.start,
            c.end,
        ],
        1,
    )
    keys = "seed seat arm scale end won winner differences attacks losses score hubs arrival cleared".split()
    records = [dict(zip(keys, row, strict=True)) for row in signals.tolist()]

    def outcome(x):
        if x["end"] == 6:
            return "tie"
        if x["end"] in (3, 4):
            return "unfinished"
        return "win" if x["won"] else "loss"

    stats = []
    for i in (0, 2):
        stats.append(
            compare(
                [
                    dict(
                        pair=str(records[j]["seed"]),
                        reference=outcome(records[j]),
                        trial=outcome(records[j + 1]),
                    )
                    for j in range(i, len(records), 4)
                ]
            )
        )
    return dict(
        rows=records, comparisons=stats, elite=elite, consultations=int(c.turns.sum())
    )
