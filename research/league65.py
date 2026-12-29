"""Single timeline, simultaneous treatment reversal and survival panels."""

import argparse
import json
import lzma
from pathlib import Path

import torch

from .ablation63 import build
from .advisor60 import restore
from .evolve63 import BASE, decide, search
from .funnel65 import funnel
from .matched65 import paired
from .realm65 import campaign


def records(g, c):
    rows = []
    p = g.paths
    data = torch.stack(
        [p.route, p.peak, p.stage, g.winners, g.score, c.treatment, g.alive], -1
    ).tolist()
    for i, values in enumerate(data):
        for seat, (route, level, stage, win, score, boost, alive) in enumerate(values):
            rows.append(
                dict(
                    run=i,
                    seat=seat,
                    route=route,
                    peak=level,
                    stage=stage,
                    win=bool(win),
                    score=score,
                    iron=bool(boost),
                    alive=bool(alive),
                )
            )
    return rows


@torch.inference_mode()
def trial(
    seats, model, bank, count=16, seed=151000, device="cuda", *, only=False, **options
):
    # The two arms use identical random keys. All AI bonus flags reverse together.
    n = 1 if only else 2
    case = torch.arange(n * count, device=device) // n
    cfg = campaign(bank, seats, bank["initial"], **options)
    if n == 2:
        cfg.rotation = "paired"
    g, c, _ = build(
        seats,
        model,
        list(range(seed, seed + count)),
        n,
        device,
        scale=case.new_tensor([1, 5, 25])[case % 3],
        arrival=torch.where(case % 2 == 0, 40, 10),
        campaign=cfg,
    )
    genes = g.z.new_zeros((*g.z.shape, len(BASE)))
    s = g.e.s
    checkpoints = {}
    for i in range(60):
        g.step(decide(g, c, genes))
        if i in (0, 3, 19, 39, 59):
            print("turn", i + 1, "errors", int(g.error), flush=True)
            checkpoints[2205 + 5 * i] = (
                torch.stack(
                    [s.size, s.tech_level.sum(1), s.picks, g.e.b.naval + s.naval_gain],
                    1,
                )
                .view(-1, 16, 4)
                .tolist()
            )
    if (
        int(g.error)
        or not torch.equal(c.neural_calls, c.turns)
        or not (g.result > 0).all()
    ):
        raise RuntimeError("unverified campaign")
    rows = records(g, c)
    compare = None
    if n == 2:
        assert (c.treatment.sum(1) == 8).all()
        compare = paired(
            [
                dict(
                    x,
                    seed=seed + x["run"] // 2,
                    arm=x["run"] % 2,
                    win=x["win"]
                    and sum(w["win"] for w in rows[16 * x["run"] : 16 * x["run"] + 16])
                    == 1,
                )
                for x in rows
            ]
        )
    paths = funnel(
        [
            dict(x, won=x["win"] and int(g.result[x["run"]]) == 5)
            for x in rows
            if x["route"]
        ],
        {1: 4, 2: 2, 3: 5},
    )
    f = c.fronts
    return dict(
        outcomes=g.result.bincount(minlength=7).tolist(),
        errors=int(g.error),
        eliminated=int((~g.alive).sum()),
        war_steps=int(c.war_turns.sum()),
        consulted=int(c.turns.sum()),
        arrivals=(f.arrival > 0).sum(0).tolist(),
        fronts=torch.stack(
            [f.arrival, f.cleared, f.stage, f.loss, f.taken], -1
        ).tolist(),
        living=g.alive.sum(1).tolist(),
        sleep_gate=c.fronts.first_eligible.tolist(),
        delayed=c.fronts.delayed.sum(0).tolist(),
        strongest_pending=c.fronts.peak.tolist(),
        endings=g.result.tolist(),
        weapons=int(c.science.power.sum()),
        discoveries=int(c.science.value.sum()),
        cleared=(f.cleared > 0).sum(0).tolist(),
        losses=f.loss.sum(0).tolist(),
        land_lost=f.taken.sum(0).tolist(),
        points=[int((g.paths.points * (g.paths.route == j)).max()) for j in (1, 2, 3)],
        growth=int(g.paths.hearts.max()),
        routes=paths,
        paired=compare,
        checkpoints=checkpoints,
        early_tech=int((c.science.first > 0).sum()),
        projects={
            k: int(((p.kind == j) & (p.stage > 0)).sum())
            for j, k in enumerate(c.works.names)
            for p in [c.wonder if j < 2 else c.works]
        },
        finished=int((c.works.completed + c.wonder.completed).sum()),
        wonder_unlocks=int(c.science.wonders.sum()),
        extra_ships=int(c.shipyard_gain.sum()),
        ascensions={k: int(c.gov.active(s, k).sum()) for k in c.gov.keys[20:]},
        rows=rows,
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "mode", choices=["paired", "survival", "search", "sleepers", "response"]
    )
    p.add_argument("out", type=Path)
    p.add_argument("--openings", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--rules", type=Path, required=True)
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--count", type=int, default=16)
    p.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    a = p.parse_args()
    if a.out.exists() or min(a.count, a.rounds) < 1:
        raise ValueError("need fresh output and positive sizes")
    if a.device == "cuda":
        torch.cuda.set_per_process_memory_fraction(0.035)
    model = restore(a.model, a.device)
    bank = json.loads(lzma.decompress(a.rules.read_bytes()))
    if len(bank.get("initial", [])) != 16:
        raise ValueError(
            "compile rules with --initial containing 16 opening technology lists"
        )
    data = json.loads(lzma.decompress(a.openings.read_bytes()))
    seats = data["main"]["empires"] + data["second"]["empires"]
    if a.mode == "search":
        result = search(
            seats,
            model,
            a.device,
            a.rounds,
            campaign=campaign(bank, seats, bank["initial"]),
        )
    else:
        result = trial(
            seats,
            model,
            bank,
            a.count,
            device=a.device,
            survival=a.mode == "survival",
            sleepers=a.mode in ("sleepers", "response"),
            local_response=a.mode == "response",
        )
    with a.out.open("x") as f:
        json.dump(result, f, allow_nan=False)


if __name__ == "__main__":
    main()
