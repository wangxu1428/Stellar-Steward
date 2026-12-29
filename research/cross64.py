"""Each policy controls each seat on exactly the same replicated worlds."""

import torch

from .evolve63 import BASE, match
from .objectives63 import Bounded

ECON = [1, 8, 0, 3, 0, 0, 0, 0]
PIVOT = [1, 8, 0, 3, 0, 0, 3, 0]


@torch.inference_mode()
def cross(
    seats,
    model,
    device="cuda",
    *,
    count=32,
    offset=200000,
    campaign=Bounded,
    variants=None,
):
    variants = variants or [ECON, PIVOT]
    width = 1 + 16 * len(variants)
    ix = torch.arange(count * width, device=device)
    col = ix % width
    pos = (col - 1) % 16
    variant = (col + 15) // 16
    genes = (
        ix.new_tensor([BASE, *variants])[variant, None, :]
        * (torch.arange(16, device=device) == pos[:, None])[..., None]
    )
    seeds = list(range(offset, offset + count))
    # Scale and arrival are assigned by layout, never by policy.
    g, c, wins = match(seats, model, seeds, genes, device, campaign=campaign)
    ids = ix[col > 0]
    seat = pos[ids]
    ref = ids - col[ids]
    signals = [ix[ids] // width + offset, seat, variant[ids], g.scale[ids]]
    fields = "seed seat variant scale".split()
    for a, name in ((ref, "base"), (ids, "trial")):
        signals.extend(
            [
                wins[a, seat],
                g.result[a],
                g.score[a, seat],
                g.stats["loss"][a, seat],
                g.stats["short"][a, seat],
                g.alive[a, seat],
                g.paths.route[a, seat],
                g.paths.stage[a, seat],
            ]
        )
        fields += [
            name + "_" + k
            for k in "won end score losses short alive route stage".split()
        ]
    return dict(
        fields=fields,
        rows=torch.stack(signals, 1).tolist(),
        variants=variants,
        worlds=g.batch,
        consultations=int(c.turns.sum()),
        errors=int(g.error),
    )
