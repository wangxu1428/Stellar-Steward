"""Evaluate the entire top tie without breaking it by population index."""

import torch

from .evolve63 import BASE, match
from .paired63 import compare


def finalists(last):
    top = max(last["wins"])
    if top <= 0:
        raise ValueError("no selection signal")
    return [BASE] + [
        x
        for x, w in zip(last["population"], last["wins"], strict=True)
        if w == top and x != BASE
    ]


@torch.inference_mode()
def panel(seats, model, last, device="cuda", offset=120000, blocks=8):
    variants = finalists(last)
    count = 16 * blocks
    width = len(variants)
    if width < 2:
        raise ValueError("no challenger")
    seeds = list(range(offset, offset + count))
    rows = torch.arange(count * width, device=device)
    case = rows // width
    pos = case % 16
    focus = torch.arange(16, device=device) == pos[:, None]
    genes = focus[..., None] * rows.new_tensor(variants)[rows % width, None, :]
    g, c, win = match(seats, model, seeds, genes, device)
    simple = torch.where(g.winners.sum(1) == 1, g.winners.long().argmax(1), -1)
    signals = torch.stack(
        [
            case + offset,
            pos,
            rows % width,
            g.result,
            win[rows, pos],
            simple,
            g.scale,
            g.ended,
            g.stats["attacks"][rows, pos],
            g.stats["loss"][rows, pos],
            g.score[rows, pos],
            c.broken,
            c.start,
            c.end,
            g.paths.route[rows, pos],
            c.style[rows, pos],
        ],
        1,
    )
    keys = "seed seat variant end won winner scale turn attacks losses score hubs arrival cleared route style".split()
    records = [dict(zip(keys, row, strict=True)) for row in signals.tolist()]

    def outcome(x):
        if x["end"] == 6:
            return "tie"
        if x["end"] in (3, 4):
            return "unfinished"
        return "win" if x["won"] else "loss"

    stats = []
    for i in range(1, width):
        data = compare(
            [
                dict(
                    pair=str(records[j]["seed"]),
                    reference=outcome(records[j]),
                    trial=outcome(records[j + i]),
                )
                for j in range(0, len(records), width)
            ]
        )
        data["bonferroni"] = min(1, data["p_value"] * (width - 1))
        stats.append(data)
    return dict(
        rows=records,
        comparisons=stats,
        variants=variants,
        consultations=int(c.turns.sum()),
    )
