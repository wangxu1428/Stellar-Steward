"""Fit a small student to full-horizon planning labels from training starts only."""

import argparse
import hashlib
import json
import lzma
from pathlib import Path

import torch

from .env60 import FEATURES, GOALS
from .intent60 import ACTIONS
from .metrics60 import paired
from .policy60 import fit
from .train60 import demo, evaluate, fingerprint, opening, report


def read_training(directory, seal):
    folder = Path(directory)
    meta = json.loads((folder / "complete.json").read_bytes())
    if (
        meta["purpose"] != "training"
        or meta["split"] != seal["train_digest"]
        or meta["policy"] != seal["checkpoint"]
    ):
        raise ValueError("wrong purpose, source or split")
    settings = seal["settings"]
    if (
        settings["goals"] != list(GOALS)
        or settings["actions"] != list(ACTIONS)
        or settings["features"] != FEATURES
    ):
        raise ValueError("interface changed")
    x, q = [], []
    width = seal["train_seats"] * len(GOALS)
    period = settings["interval"]
    expected = width * ((settings["months"] + period - 1) // period)
    with (folder / "train.jsonl").open(encoding="utf8") as handle:
        for i, line in enumerate(handle):
            row = json.loads(line)
            obs, label = row["input"], row["label"]
            if (
                row["purpose"] != "training"
                or row["row"] != i % width
                or set(obs) != {"month", "goal", "features"}
                or len(obs["features"]) != FEATURES
                or obs["month"] != i // width * period
                or obs["goal"] != GOALS[i % len(GOALS)]
                or label["terminal"] != (i >= expected - width)
                or [a["action"] for a in label["alternatives"]] != list(ACTIONS)
            ):
                raise ValueError("incomplete or misordered training records")
            x.append(obs["features"])
            q.append([a["value"] for a in label["alternatives"]])
    if len(x) != expected or expected != meta["decisions"]:
        raise ValueError("decision count mismatch")
    return torch.tensor(x, dtype=torch.float32), torch.tensor(q, dtype=torch.float32)


def distill(data, model_dir, records, out, device="cpu"):
    from .advisor60 import restore

    parent = restore(model_dir, device)
    seal = json.loads((Path(model_dir) / "seal.json").read_bytes())
    groups = opening(data)
    if any(fingerprint(groups[k]) != seal[k + "_digest"] for k in ("train", "validation")):
        raise ValueError("different split")
    x, q = read_training(records, seal)
    args = seal["settings"]
    student, stats = fit(x.to(device), q.to(device), seed=args["seed"], epochs=args["epochs"])
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    checkpoint = out / "policy.pt"
    torch.save({k: t.cpu() for k, t in student.state_dict().items()}, checkpoint)
    derived = {
        k: seal[k]
        for k in (
            "settings",
            "train_digest",
            "validation_digest",
            "train_seats",
            "validation_seats",
        )
    }
    derived.update(
        by_goal=seal["by_goal"],
        parent=seal["checkpoint"],
        fit=stats,
        states=len(x),
        checkpoint=hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
    )
    (out / "seal.json").write_text(json.dumps(derived, allow_nan=False, indent=2))
    result = {}
    for key in ("validation", "test"):
        values, delays, moves = evaluate(
            groups[key],
            args["months"],
            args["interval"],
            device,
            [parent, student, tuple(seal["by_goal"])],
        )
        a, b, c = [report(values, delays, moves, i) for i in range(3)]
        result[key] = {
            "parent": a,
            "student": b,
            "rule": c,
            "vs_parent": paired(a["seats"], b["seats"]),
            "vs_rule": paired(c["seats"], b["seats"]),
        }
    (out / "result.json").write_text(json.dumps(result, allow_nan=False, indent=2))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("model_dir", type=Path)
    ap.add_argument("records", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    ap.add_argument("--openings", type=Path)
    args = vars(ap.parse_args())
    src = args.pop("openings")
    print(
        json.dumps(
            distill(json.loads(lzma.decompress(src.read_bytes())) if src else demo(), **args)
        )
    )
