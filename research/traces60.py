"""Distillation records for training starts or read-only review of test seats.

Only the 'input' portion is a decision-time observation. All continuations,
costs and labels are simulation results. Never supply them to the decision maker.
"""

import argparse
import json
import lzma
from pathlib import Path

import torch

from .advisor60 import restore, review
from .env60 import GOALS
from .intent60 import ACTIONS
from .policy60 import choose
from .train60 import demo, fingerprint, make, opening


@torch.no_grad()
def records(env, model):
    """Generate one decision record per row per period, preserving temporal order."""
    previous = None
    projected = env.value()
    while not env.done:
        month = env.s.elapsed
        state = env.observation()
        model_action = choose(model, state)
        result = review(env, model, previous)
        selected = result["plan"][:, 0]
        if previous is not None:
            torch.testing.assert_close(env.value() + result["incumbent"], projected)
        projected = env.value() + result["selected"]
        previous = result["plan"][:, 1:]
        _, reward, done, info = env.step(selected)
        q = result["returns"]
        for i in range(env.n):
            proposed = int(model_action[i])
            action = int(selected[i])
            baseline = float(result["baseline"][i])
            yield {
                "row": i,
                "input": {
                    "month": month,
                    "goal": GOALS[int(env.goals[i])],
                    "features": state[i].tolist(),
                },
                "label": {
                    "model": ACTIONS[proposed],
                    "selected": ACTIONS[action],
                    "step_reward": float(reward[i]),
                    "remaining_value": float(result["selected"][i]),
                    "gain_over_balanced": float(result["selected"][i]) - baseline,
                    "gain_over_model": float(result["selected"][i] - result["learned"][i]),
                    "alternatives": [
                        {
                            "action": name,
                            "value": float(q[i, j]),
                            "first_period": float(result["first_period"][i, j]),
                            "shortage_months": int(result["shortage_months"][i, j]),
                        }
                        for j, name in enumerate(ACTIONS)
                    ],
                    "unmet_fixed": info["unmet"][i].tolist(),
                    "terminal": done,
                },
            }
    torch.testing.assert_close(env.value(), projected)


def export(data, folder, out, *, test=False, device="cpu"):
    """Training samples are emitted only for the exact original training partition."""
    model = restore(folder, device)
    seal = json.loads((Path(folder) / "seal.json").read_bytes())
    args = seal["settings"]
    groups = opening(data)
    for name in ("train", "validation"):
        if fingerprint(groups[name]) != seal[name + "_digest"]:
            raise ValueError("training split or opening changed")
    purpose = "evaluation_only" if test else "training"
    seats = groups["test" if test else "train"]
    env = make(seats, args["months"], args["interval"], device)
    target = Path(out)
    target.mkdir(parents=True, exist_ok=False)
    file = target / ("evaluation.jsonl" if test else "train.jsonl")
    counts = {"decisions": 0, "changed": 0, "delayed": 0}
    with file.open("x", encoding="utf-8") as handle:
        for row in records(env, model):
            row["purpose"] = purpose
            label = row["label"]
            counts["decisions"] += 1
            counts["changed"] += int(label["model"] != label["selected"])
            chosen = label["alternatives"][ACTIONS.index(label["selected"])]
            baseline = label["alternatives"][0]
            counts["delayed"] += int(
                chosen["first_period"] < baseline["first_period"]
                and chosen["value"] > baseline["value"]
            )
            handle.write(json.dumps(row, allow_nan=False) + "\n")
    expected = (
        len(seats) * len(GOALS) * ((args["months"] + args["interval"] - 1) // args["interval"])
    )
    if counts["decisions"] != expected:
        raise RuntimeError("incomplete episode")
    stamp = dict(purpose=purpose, split=fingerprint(seats), policy=seal["checkpoint"], **counts)
    (target / "complete.json").write_text(json.dumps(stamp, indent=2))
    return stamp


def main():
    p = argparse.ArgumentParser()
    p.add_argument("model", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--openings", type=Path)
    p.add_argument("--evaluation-only", action="store_true")
    p.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    args = p.parse_args()
    data = json.loads(lzma.decompress(args.openings.read_bytes())) if args.openings else demo()
    print(
        json.dumps(
            export(data, args.model, args.out, test=args.evaluation_only, device=args.device)
        )
    )


if __name__ == "__main__":
    main()
