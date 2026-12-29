"""Population self-play with common random numbers and one-seat interventions."""

import json
from pathlib import Path
from random import Random

import torch

from .ablation63 import build
from .objectives63 import Bounded
from .paired63 import compare

# Zero inherits the original assistant. No adversary labels or future events as input.
GENES = (9, 9, 9, 3, 4, 3, 4, 2)
BASE = [0] * len(GENES)


def mutate(rng, source):
    child = source.copy()
    for i in rng.sample(range(len(child)), rng.randint(1, 3)):
        child[i] = (child[i] + rng.randrange(1, GENES[i] + 1)) % (GENES[i] + 1)
    return child


def decide(g, c, genes):
    order = c.plan(g)
    start, middle, stress, clock, war, pact, route, aid = genes.unbind(-1)
    alert = g.war.any(2) | (g.hazard > 0)[:, None] | g.danger.any(1, keepdim=True)
    choice = torch.where(
        alert, stress, torch.where(g.turn < 4 + clock * 4, start, middle)
    )
    order["industry"] = torch.where(choice > 0, choice - 1, order["industry"])
    force = g.starting + g.view(g.e.s.ships)
    relative = force[:, None, :] * 100 // force[:, :, None].clamp_min(1)
    eligible = (
        g.alive[:, None, :]
        & ~g.pact
        & ~torch.eye(g.n, dtype=torch.bool, device=g.z.device)
    )
    eligible &= c.contact.cool == 0
    eligible &= relative < (war[..., None] - 1) * 55
    weight = relative - 50 * g.war.any(2)[:, None, :] - 100 * g.danger[:, None, :]
    target = weight.masked_fill(~eligible, 10**8).argmin(2)
    order["target"] = torch.where(
        war == 0, order["target"], torch.where(eligible.any(2), target, -1)
    )
    offer = torch.where(pact == 3, alert.long(), pact - 1)
    order["offer"] = torch.where(pact == 0, order["offer"], offer)
    want = (route - 1).clamp_min(0)
    legal = g.legal().gather(2, (want - 1).clamp_min(0)[..., None]).squeeze(2)
    override = (route == 1) | ((route >= 2) & legal)
    order["ambition"] = torch.where(override, want, order["ambition"])
    order["commit"] = torch.where(aid > 0, aid * 40, order["commit"])
    return order


@torch.inference_mode()
def match(
    seats,
    model,
    seeds,
    genes,
    device,
    *,
    focal=None,
    styles=None,
    campaign=Bounded,
    legacy_schedule=False,
):
    b, n, _ = genes.shape
    if n != 16 or b % len(seeds):
        raise ValueError("unbalanced layout")
    width = b // len(seeds)
    case = torch.arange(b, device=device) // width
    scale = case.new_tensor([1, 5, 25])[case % 3]
    timing = case if legacy_schedule else case + case // 16
    arrival = torch.where(timing % 2 == 0, 40, 10)
    g, c, _ = build(
        seats,
        model,
        seeds,
        width,
        device,
        scale=scale,
        arrival=arrival,
        campaign=campaign,
    )
    if styles is not None:
        c.style = torch.where(focal, c.style, styles[:, None])
    for t in range(60):
        g.step(decide(g, c, genes))
        if t % 10 == 9 and (g.result > 0).all():
            break
    if (
        int(g.error)
        or not (g.result > 0).all()
        or not torch.equal(c.turns, c.neural_calls)
    ):
        raise RuntimeError("incomplete trial or missing assistant")
    wins = g.winners & (g.winners.sum(1, keepdim=True) == 1)
    return g, c, wins


def bracket(seats, model, pop, rnd, device, campaign=Bounded):
    seeds = list(range(9000 + rnd * 32, 9032 + rnd * 32))
    # Every genome faces all 15 rivals, in every seat twice.
    idx = torch.arange(16, device=device)
    offset = torch.arange(32, device=device)
    order = (idx[None, :] + offset[:, None]) % 16
    genes = idx.new_tensor(pop)[order]
    g, c, wins = match(seats, model, seeds, genes, device, campaign=campaign)
    counts = torch.zeros_like(idx).scatter_add_(
        0, order.flatten(), wins.long().flatten()
    )
    return dict(
        wins=counts.tolist(),
        outcomes=g.result.bincount(minlength=7).tolist(),
        consultations=int(c.turns.sum()),
        champions=order.masked_fill(~wins, -1).amax(1).tolist(),
        routes=(g.paths.route * wins).sum(1).tolist(),
        years=(2200 + 5 * g.ended).tolist(),
    )


def search(seats, model, device="cuda", rounds=4, path=None, campaign=Bounded):
    history = []
    if path and Path(path).exists():
        history = json.loads(Path(path).read_text())
    for rnd in range(len(history), rounds):
        rng = Random(4163 + rnd)
        if not history:
            parents = [BASE]
        else:
            parents = history[-1]["elite"]
        pop = [BASE] + [p for p in parents if p != BASE]
        while len(pop) < 16:
            gene = mutate(rng, rng.choice(parents))
            if gene not in pop:
                pop.append(gene)
        stats = bracket(seats, model, pop, rnd, device, campaign)
        if not sum(stats["wins"]):
            raise RuntimeError("no terminal learning signal")
        best = sorted(range(16), key=lambda j: -stats["wins"][j])[:4]
        history.append(dict(population=pop, elite=[pop[j] for j in best], **stats))
        if path:
            tmp = Path(path).with_suffix(".tmp")
            tmp.write_text(json.dumps(history))
            tmp.replace(path)
        print("round", rnd + 1, stats["wins"], "elite", pop[best[0]], flush=True)
    return history


@torch.inference_mode()
def challenge(
    seats,
    model,
    champion,
    device="cuda",
    offset=70000,
    repeats=1,
    campaign=Bounded,
    legacy_schedule=False,
):
    # Each block crosses all four opposing schools with all 16 seats.
    count = 64 * repeats
    seeds = list(range(offset, offset + count))
    variants = [
        BASE,
        champion,
        BASE[:4] + champion[4:],
        champion[:4] + BASE[4:6] + champion[6:],
        champion[:6] + BASE[6:],
    ]
    width = len(variants)
    row = torch.arange(count * width, device=device)
    case = row // width
    pos = case % 16
    schools = (case // 16) % 4
    focal = torch.arange(16, device=device)[None, :] == pos[:, None]
    genes = row.new_tensor(variants)[row % width, None, :] * focal[:, :, None]
    g, c, wins = match(
        seats,
        model,
        seeds,
        genes,
        device,
        focal=focal,
        styles=schools,
        campaign=campaign,
        legacy_schedule=legacy_schedule,
    )
    data = torch.stack(
        [
            case + offset,
            schools,
            pos,
            g.result,
            wins[row, pos],
            g.ended,
            g.paths.route[row, pos],
            g.stats["attacks"][row, pos],
            g.stats["loss"][row, pos],
            c.broken,
            c.start,
            g.scale,
            g.winners.sum(1),
            (g.winners * g.paths.route).sum(1),
            c.style[row, pos],
        ],
        1,
    ).tolist()
    keys = "seed school seat result success turn route attacks losses hubs start scale victors winning_route style".split()
    records = [
        dict(zip(keys, line, strict=True), variant=i % width)
        for i, line in enumerate(data)
    ]

    def outcome(x):
        if x["result"] in (3, 4):
            return "unfinished"
        if x["result"] == 6:
            return "tie"
        return "win" if x["success"] else "loss"

    def contrast(i, j, school=None):
        pairs = []
        for k in range(0, len(records), width):
            a, b = records[k + i], records[k + j]
            if school is None or a["school"] == school:
                pairs.append(
                    dict(pair=str(a["seed"]), reference=outcome(a), trial=outcome(b))
                )
        return compare(pairs)

    return dict(
        champion=champion,
        variants=variants,
        records=records,
        overall=contrast(0, 1),
        schools=[contrast(0, 1, i) for i in range(4)],
        component=[contrast(i, 1) for i in range(2, 5)],
        consultations=int(c.turns.sum()),
    )
