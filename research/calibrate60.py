"""Offline-only comparison against recorded outcomes. No updates to the policy.

Generate predictions from the opening before reading outcomes. Observed opponents
and orders are uncontrolled, so these are drift estimates, not causal effects.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from .industrial56 import simulate, split, start
from .production56 import BASKET, S, inputs
from .score56 import check_labels, observations


def project(seats, months, device):
    neutral = split(simulate(seats, months, device=device)[0])
    b = inputs(seats)
    stock = b.stock.clone()
    ref = []
    for _ in range(months):
        stock = torch.minimum((stock + b.net[:, :8]).clamp_min(0), b.limit)
        ref.append(stock.masked_fill(~b.valid, -1))
    return (
        neutral["stock"].cpu().numpy(),
        torch.stack(ref).numpy(),
        neutral["net"][..., :8].cpu().numpy(),
        neutral["industry"][..., [2, 0]].cpu().numpy(),
    )


def compare(prediction, target):
    predicted, simple, net, metadata = prediction
    if target.shape[1:] != (*predicted.shape[:-1], 18):
        raise ValueError("misaligned holdout")
    obs = target[..., :8]
    mask = obs >= 0
    if np.any((predicted[None] < 0) & mask):
        raise ValueError("forecast hides an observed currency")

    def mae(err, valid, scale=S):
        return float(np.abs(err)[valid].mean() / scale) if valid.any() else None

    result = {}
    for end in sorted({1, min(12, len(net)), min(60, len(net)), len(net)}):
        i = end - 1
        valid = mask[:, i]
        actual = obs[:, i]
        diff = predicted[i] - actual
        ref = simple[i] - actual
        amounts = {}
        for k, resource in enumerate(BASKET):
            ok = valid[..., k]
            amounts[resource] = {
                "n": int(ok.sum()),
                "forecast": mae(diff[..., k], ok),
                "constant_net": mae(ref[..., k], ok),
            }
        flow = target[:, i, :, 8:16]
        ratios = (np.sign(net[i]) != np.sign(flow))[valid]
        structural = target[:, i, :, 16:18]
        result[str(end)] = {
            "resources": amounts,
            "sign_disagreement": float(ratios.mean()) if ratios.size else None,
            "worlds_mae": mae(metadata[i, :, 1] - structural[..., 1], structural[..., 1] >= 0, 1),
            "size_mae": mae(metadata[i, :, 0] - structural[..., 0], structural[..., 0] >= 0, 1),
        }
    return {
        "observed": int(mask.sum()),
        "recorded_histories": len(obs),
        "seats": target.shape[2],
        "horizons": result,
    }


def assess(folder, device="cpu"):
    folder = Path(folder)
    entry = start(folder, "second")
    prediction = project(entry["empires"], entry["months"], device)
    target, fields, _, _ = observations(folder, "second", entry)
    check_labels(entry["empires"], target, fields)
    return compare(prediction, target)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--device", default="cpu", choices=("cpu", "cuda"))
    args = p.parse_args()
    print(json.dumps(assess(args.folder, args.device), allow_nan=False))
