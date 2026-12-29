"""Run calibrated population search or independent, paired audit panels offline."""

import argparse
import hashlib
import json
import lzma
from pathlib import Path

import torch

from .advisor60 import restore
from .arsenal64 import Calibrated
from .burden64 import Stress, early
from .cross64 import ECON, cross
from .evolve63 import search
from .league63 import bind, manifest
from .mirrors64 import mirrors
from .plateau63 import finalists
from .pulse64 import pulse


def run(args):
    if args.rounds < 1 or args.rounds > 1024:
        raise ValueError("unsupported population horizon")
    key = manifest(args.openings, args.model)
    for name in (
        "arsenal64",
        "burden64",
        "run64",
        "cross64",
        "mirrors64",
        "pulse64",
        "doctrine56",
        "ledger54",
        "frozen55",
        "joint54",
    ):
        key[name] = hashlib.sha256(
            Path(__file__).with_name(name + ".py").read_bytes()
        ).hexdigest()
    key["mode"] = args.mode
    key["device"] = args.device
    bind(args.folder, key)
    target = args.folder / (
        f"search-{args.rounds}.json" if args.mode == "search" else "result.json"
    )
    if target.exists():
        raise FileExistsError("completed panel, use a fresh destination")
    data = json.loads(lzma.decompress(args.openings.read_bytes()))
    seats = data["main"]["empires"] + data["second"]["empires"]
    if len(seats) != 16:
        raise ValueError("expected sixteen seats")
    if args.device == "cuda":
        torch.cuda.set_per_process_memory_fraction(0.035)
    model = restore(args.model, args.device)
    if args.mode == "search":
        history = search(
            seats,
            model,
            args.device,
            args.rounds,
            args.folder / "population.json",
            campaign=Calibrated,
        )
        if len(history) != args.rounds:
            raise ValueError("cannot rewind a population")
        selected = finalists(history[-1])
        result = dict(history=history, finalists=selected)
    elif args.mode == "mirror":
        result = mirrors(
            seats, model, args.device, count=32, offset=265000, campaign=Calibrated
        )
    elif args.mode == "burden":
        result = early(seats, args.device)
    elif args.mode == "over":
        result = cross(
            seats,
            model,
            args.device,
            count=32,
            offset=303000,
            campaign=Stress,
            variants=[ECON],
        )
    elif args.mode == "mixed":
        result = cross(
            seats,
            model,
            args.device,
            count=32,
            offset=303000,
            campaign=Calibrated,
            variants=[ECON],
        )
    else:
        result = pulse(seats, model, args.device)
    with target.open("x", encoding="utf8") as file:
        json.dump(result, file, allow_nan=False)
    print(target)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "mode", choices=("mixed", "mirror", "pulse", "search", "burden", "over")
    )
    p.add_argument("folder", type=Path)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--openings", type=Path, required=True)
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    run(p.parse_args())


if __name__ == "__main__":
    main()
