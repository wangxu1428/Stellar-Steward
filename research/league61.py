"""Matched tournaments. Swap one economic controller while keeping rivals and RNG fixed."""

import argparse
import hashlib
import json
import lzma
import time
from pathlib import Path

import torch

from .advisor60 import restore
from .industrial56 import S
from .paths61 import NAMES
from .policy60 import choose
from .tactics61 import TYPES, intervene, persona
from .train60 import demo
from .world61 import ENDS, Galaxy


def select_path(x):
    """Optional policy. Consider economics and rivals before spending the perk."""
    food = x["stock"][..., 2] // S
    alloys = x["stock"][..., 4] // S
    fleet = x["fleet"]
    strength = fleet * x["alive"].sum(1, keepdim=True)
    rivals = (fleet * x["alive"]).sum(1, keepdim=True).clamp_min(1)
    military = (strength * 100 // rivals).clamp_max(220) + x["land"] * 3
    science = x["known"][..., 1::4].sum(2) * 38 + alloys // 200
    biology = food // 140 + fleet.clamp_max(90)
    conventional = 115 + 12 * x["pact"].sum(2)
    options = torch.stack((military, science, biology), 2).masked_fill(~x["legal"], -1)
    choice = torch.cat((conventional[..., None], options), 2).argmax(2)
    return torch.where(x["route"] > 0, x["route"], choice)


def decisions(
    g, styles, model=None, controller=None, prior=(205, 5772), adaptive=False
):
    """Public-state bots. 0 compact science, 1 attacker, 2 scholar, 3 breeder, 4 diplomat."""
    z = g.z
    x = g.observe()
    if adaptive:
        choice = select_path(x)
        styles = torch.where(choice > 0, choice, torch.where(styles == 4, 4, 0))
    year = g.turn * 5
    enemy = x["alive"][:, None, :] & ~torch.eye(g.n, dtype=torch.bool, device=z.device)
    threat = x["threat"][:, None, :] & enemy
    threatened = threat.any(2)
    invader = styles == 1
    breeder = styles == 3
    priority = torch.where(invader | breeder, 2, torch.where(styles == 4, 3, 1))
    ambition = torch.where(styles <= 3, styles, 0)
    aggressive = invader & (year >= 40)
    scores = g.noise(4, g.n) // 200000 + x["fleet"][:, None, :]
    scores = scores - 100000 * threat - 1000 * x["war"]
    target = scores.masked_fill(~enemy, 999999).argmin(2)
    at_war = x["war"].any(2)
    risk = torch.where(at_war, prior[1], prior[0])
    # A pairwise transition prior is a scenario input, not a fitted war model.
    hostile = (g.noise(5, 1).squeeze(2) <= risk * 100) & (styles == 0)
    target = torch.where(aggressive | threatened | hostile, target, -1)
    offer = ~invader
    want_fleet = (target >= 0) | (x["crisis"][:, None] > 0)
    economy = torch.where(
        want_fleet | (breeder & (x["stage"] >= 2)), 4, torch.where(styles == 2, 3, 0)
    )
    economy = torch.where(breeder & (x["stage"] < 2), 7, economy)
    if year < 25:
        economy = torch.where(styles == 0, 5, 2)
    if controller is not None:
        # All counterfactual policies have the same political and strategic interface.
        opening = 5 if 10 <= year < 25 else 3 if year >= 30 else 0
        pivot = 8 if year < 30 else 3
        after = torch.where(want_fleet, 4, opening)
        compact = torch.where(want_fleet, 4, pivot)
        alternative = torch.where(controller == 1, after, compact)
        if model is not None:
            learned = choose(model, x["economy"].flatten(0, 1)).reshape_as(z)
            alternative = torch.where(controller == 3, learned, alternative)
        economy = torch.where(controller > 0, alternative, economy)
    return dict(
        industry=economy,
        ambition=ambition,
        target=target,
        field=priority,
        offer=offer.long(),
        commit=torch.where(invader, 15, 65),
        invest=torch.ones_like(z),
        hunt=breeder.long(),
    )


@torch.inference_mode()
def play(
    seats,
    games,
    *,
    device="cpu",
    model=None,
    turns=60,
    seed=1,
    prior=(205, 5772),
    scenarios=False,
    adaptive=False,
    archetypes=False,
    bridge=False,
):
    n = len(seats)
    if archetypes and (model is None or not adaptive or n < 4):
        raise ValueError("archetype mode requires four seats, --model and --adaptive")
    if bridge and not archetypes:
        raise ValueError("bridge needs archetypes")
    variants = 3 if bridge else 2 if archetypes else 4 if model is not None else 3
    # Each set of rows has the same initial seats, style and crisis settings.
    seeds = [seed + i for i in range(games) for _ in range(variants)]
    row = torch.arange(len(seeds), device=device)
    group = row // variants
    seat = torch.arange(n, device=device)
    case = group % 5 if scenarios else torch.zeros_like(group)
    layout = group // 5 if scenarios else group
    styles = (seat[None, :] + layout[:, None]) % 5
    focal = layout % n
    kind = (seat[None, :] - focal[:, None] + (layout // n)[:, None]) % 4
    mask = seat[None, :] == focal[:, None]
    controller = mask.long() * (row % variants)[:, None]
    scales = torch.tensor([0, 1, 5, 25], device=device)[layout % 4]
    if archetypes:
        scales = torch.tensor([0, 1, 5, 25], device=device)[(layout // (4 * n)) % 4]
    permit = torch.arange(1, 4, device=device)
    enabled = (case[:, None, None] == 0) | (case[:, None, None] == permit)
    if scenarios:
        seeds = [seed + i // 5 for i in range(games) for _ in range(variants)]
    g = Galaxy(
        seats,
        seeds,
        device=device,
        turns=turns,
        scale=scales,
        profiles=dict(
            enabled=enabled, bio=(kind == 2) if archetypes else (styles == 3)
        ),
        goals=["research"] * (len(seeds) * n),
    )
    actions = []
    history = []
    previous, cooldown = g.z, g.z
    start = time.perf_counter()
    for i in range(turns):
        if archetypes:
            obs = g.observe()
            fallback = decisions(g, styles, prior=prior, adaptive=True)
            rules, previous, cooldown = persona(
                obs, kind, i, fallback, previous, cooldown
            )
            orders = intervene(rules, obs, controller, model)
        else:
            orders = decisions(g, styles, model, controller, prior, adaptive)
        actions.append(
            torch.where(g.alive & (g.result == 0)[:, None], orders["industry"], -1)
        )
        g.step(orders)
        history.append(
            torch.stack(
                (
                    g.land,
                    g.paths.route,
                    g.paths.peak,
                    g.paths.stage,
                    g.score,
                    g.alive.long(),
                    g.winners.long(),
                ),
                -1,
            )
        )
        if (i + 1) % 10 == 0:
            print(
                "year",
                2200 + (i + 1) * 5,
                "finished",
                int((g.result > 0).sum()),
                flush=True,
            )
        if bool((g.result > 0).all()):
            break
    seconds = time.perf_counter() - start
    history = torch.stack(history)
    actions = torch.stack(actions)
    # Results only use frames through the terminal date, including the final transition.
    index = (g.ended - 1).clamp_min(0)
    last = history[index, row]
    records = []
    for i in range(len(seeds)):
        f = int(focal[i])
        record = dict(
            seed=seeds[i],
            archetype=TYPES[int(kind[i, f])] if archetypes else None,
            controller=(
                ("baseline", "network", "hybrid")
                if archetypes
                else ("baseline", "expand_science", "compact_science", "network")
            )[i % variants],
            focal=f,
            scale=int(scales[i]),
            styles=styles[i].tolist(),
            scenario=("open", "nemesis", "genesis", "beast", "conventional")[
                int(case[i])
            ],
            end=ENDS[int(g.result[i])],
            year=int(g.ended[i]) * 5 + 2200,
            winners=torch.where(g.winners[i])[0].tolist(),
            route=g.routes[i].tolist(),
            score=g.score[i].tolist(),
            stage=last[i, :, 3].tolist(),
            level=last[i, :, 2].tolist(),
            volume=int(g.volume[i]),
            food_volume=int(g.food_volume[i]),
            fees=int(g.tax[i]),
            food=g.paths.spent_food[i].tolist(),
            metal=g.paths.spent_metal[i].tolist(),
            actions=actions[: int(g.ended[i]), i, f].tolist(),
            **{k: v[i].tolist() for k, v in g.stats.items()},
        )
        records.append(record)
    return dict(
        matched_sets=games,
        seed_count=len(set(seeds)),
        adaptive=adaptive,
        rows=len(records),
        seats=n,
        seconds=seconds,
        prior=prior,
        ends=ENDS,
        routes=NAMES,
        digest=hashlib.sha256(history.cpu().numpy().tobytes()).hexdigest(),
        violations=int(g.error),
        records=records,
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    p.add_argument("--model", type=Path)
    p.add_argument("--openings", type=Path)
    p.add_argument("--panel", choices=["main", "second"], default="second")
    p.add_argument("--games", type=int, default=4)
    p.add_argument("--turns", type=int, default=60)
    p.add_argument("--seed", type=int, default=61)
    p.add_argument("--calibration", type=Path)
    p.add_argument("--scenarios", action="store_true")
    p.add_argument("--adaptive", action="store_true")
    p.add_argument("--archetypes", action="store_true")
    p.add_argument("--bridge", action="store_true")
    args = p.parse_args()
    if args.out.exists() or args.games < 1:
        raise ValueError("use a fresh output and positive games")
    if args.device == "cuda":
        torch.cuda.set_per_process_memory_fraction(0.035)
    data = (
        json.loads(lzma.decompress(args.openings.read_bytes()))
        if args.openings
        else demo()
    )
    model = restore(args.model, args.device) if args.model else None
    prior = (
        json.loads(args.calibration.read_bytes())["start_continue_bp"]
        if args.calibration
        else (205, 5772)
    )
    result = play(
        data[args.panel]["empires"],
        args.games,
        seed=args.seed,
        prior=prior,
        device=args.device,
        model=model,
        turns=args.turns,
        scenarios=args.scenarios,
        adaptive=args.adaptive,
        archetypes=args.archetypes,
        bridge=args.bridge,
    )
    with args.out.open("x") as f:
        json.dump(result, f, allow_nan=False)
    print("DONE", result["rows"], result["seconds"], result["violations"])


if __name__ == "__main__":
    main()
