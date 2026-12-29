"""Checkpoint an isolated population. The blind panel never feeds back into search."""

import argparse
import json
import lzma
from hashlib import sha256
from pathlib import Path

import torch

from .advisor60 import restore
from .evolve63 import challenge, search
from .plateau63 import finalists, panel


def manifest(openings, weights):
    package = Path(__file__).resolve().parent
    modules = (
        "ablation63",
        "evolve63",
        "objectives63",
        "rules63",
        "snapshot63",
        "league63",
        "plateau63",
        "paired63",
        "council62",
        "congress62",
        "paths61",
        "world61",
        "league61",
        "battle61",
        "invasion61",
        "pact61",
        "exchange61",
        "tactics61",
        "deck61",
        "victory61",
        "advisor60",
        "intent60",
        "policy60",
        "env60",
        "industrial56",
        "planning56",
        "production56",
        "markets56",
        "quotes56",
        "cost55",
    )
    files = [package / (k + ".py") for k in modules]
    files.extend([openings, weights / "policy.pt", weights / "seal.json"])
    return {
        str(i) + "-" + f.name: sha256(f.read_bytes()).hexdigest()
        for i, f in enumerate(files)
    }


def bind(folder, signature):
    folder.mkdir(parents=True, exist_ok=True)
    guard = folder / "protocol.json"
    if guard.exists():
        if json.loads(guard.read_text()) != signature:
            raise ValueError("inputs or rules changed; use a new experiment directory")
    else:
        if any(folder.iterdir()):
            raise ValueError("unidentified experiment")
        with guard.open("x") as f:
            json.dump(signature, f, sort_keys=True)


def unused_panel(rounds, repeats):
    if not 1 <= rounds <= 1024 or not 1 <= repeats <= 8:
        raise ValueError("invalid number of generations or test blocks")
    return 100000 + rounds * 1024


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--openings", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument(
        "--rounds",
        type=int,
        default=4,
        help="total generations, resume from last completed round",
    )
    p.add_argument("--blocks", type=int, default=2)
    p.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    args = p.parse_args()
    offset = unused_panel(args.rounds, args.blocks)
    target = args.folder / ("test-" + str(args.rounds) + ".json")
    if target.exists():
        raise FileExistsError("generation already tested")
    if args.device == "cuda":
        torch.cuda.set_per_process_memory_fraction(0.035)
    model = restore(args.model, args.device)
    data = json.loads(lzma.decompress(args.openings.read_bytes()))
    seats = data["main"]["empires"] + data["second"]["empires"]
    if len(seats) != 16:
        raise ValueError("require 16 seats")
    signature = manifest(args.openings, args.model)
    bind(args.folder, signature)
    history = search(
        seats, model, args.device, args.rounds, args.folder / "population.json"
    )
    if len(history) != args.rounds:
        raise ValueError("cannot rewind a population")
    last = history[-1]
    candidates = finalists(last)
    if len(candidates) == 1:
        result = dict(mode="incumbent_only", reason="no tied or superior challenger")
    elif last["wins"].count(max(last["wins"])) > 1:
        result = panel(seats, model, last, args.device, offset, 4 * args.blocks)
        result["mode"] = "all_tied"
    else:
        result = challenge(
            seats, model, candidates[1], args.device, offset, args.blocks
        )
        result["mode"] = "single"
    with target.open("x") as f:
        json.dump(result, f, allow_nan=False)
    print(
        json.dumps(
            result.get("overall", result.get("comparisons", result.get("reason")))
        )
    )


if __name__ == "__main__":
    main()
