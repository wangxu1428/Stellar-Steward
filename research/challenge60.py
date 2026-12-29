"""Challenge an offline policy on independent starts and optional temporal shifts."""

import argparse
import json
import lzma
from pathlib import Path

import torch

from .advisor60 import replay, restore
from .env60 import GOALS
from .intent60 import ACTIONS
from .metrics60 import paired
from .train60 import demo, evaluate, fingerprint, make, opening


def challenge(data, folder, device="cpu", *, planning=True):
    model = restore(folder, device)
    seal = json.loads((Path(folder) / "seal.json").read_bytes())
    settings = seal["settings"]
    months, interval = settings["months"], settings["interval"]
    groups = opening(data)
    for name in ("train", "validation"):
        if fingerprint(groups[name]) != seal[name + "_digest"]:
            raise ValueError("different model fixture")
    fixed = tuple(seal["by_goal"])
    panels = {"second": groups["test"]}
    for name in ("later", "last"):
        if name in data:
            panels[name] = data[name]["empires"]
    result = {}
    for name, seats in panels.items():
        returns, lack, moves = evaluate(seats, months, interval, device, [0, fixed, model])
        histogram = torch.bincount(moves[:, 2].flatten(), minlength=len(ACTIONS))
        baseline, rule, net = returns.mean(2).tolist()
        row = {
            "independent_of_training_history": name == "second",
            "empire_count": len(seats),
            "balanced": returns[0].mean().item(),
            "goal_rule": returns[1].mean().item(),
            "model": returns[2].mean().item(),
            "model_vs_rule": paired(rule, net),
            "shortage_months": lack.double().mean((1, 2)).tolist(),
            "choices": dict(zip(ACTIONS, histogram.tolist())),
            "single_action": int((histogram > 0).sum()) == 1,
        }
        if planning:
            env = make(seats, months, interval, device)
            score, steps = replay(env, model)
            per_goal = score.view(len(seats), len(GOALS)).cpu()
            row.update(
                planner=per_goal.mean().item(),
                planner_vs_rule=paired(rule, per_goal.mean(1).tolist()),
                planner_shortage_months=env.short_months.double().mean().item(),
                best_constant=steps[0]["best_fixed"].mean().item(),
            )
        result[name] = row
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("--openings", type=Path)
    parser.add_argument("--no-planning", action="store_true")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    args = parser.parse_args()
    data = json.loads(lzma.decompress(args.openings.read_bytes())) if args.openings else demo()
    print(
        json.dumps(
            challenge(data, args.model_dir, args.device, planning=not args.no_planning),
            allow_nan=False,
            indent=2,
        )
    )
