"""Read-only scorecard for aggregate milestones from galaxy32.

No model, save file, network or credentials are necessary. Per-episode comparisons
are available against the frozen model and the union of rules. Per-rule marginal
counts do not identify which individual episodes changed.
"""
import argparse
import json
from pathlib import Path
from math import sqrt
import numpy as np

from . import dynamic28 as sim, tools32 as env


def count(value, limit):
    if type(value) is not int or not 0 <= value <= limit:
        raise ValueError("invalid count")
    return value


def audit_row(raw):
    trained = raw["trained"]
    n = trained["model"]["n"]
    if type(n) is not int or n <= 0:
        raise ValueError("invalid episode count")

    def wins(r):
        if count(r["n"], n) != n:
            raise ValueError("unequal episode counts")
        return count(r["success"], n)

    a, b = wins(trained["model"]), wins(raw["base"])
    rules = {k: wins(trained["rules"][k]) for k in ("balance", "forecast", "reactive")}
    gain, loss = count(raw["gains"], n), count(raw["losses"], n)
    if a-gain != b-loss or gain > a or loss > b or a+loss > n:
        raise ValueError("frozen-model pairing mismatch")
    only = count(trained["unique"], a)
    missed = count(trained["missed"], n-a)
    union = a-only+missed
    if not max(rules.values()) <= union <= sum(rules.values()):
        raise ValueError("rule union mismatch")
    unique = count(raw["unique"], min(gain, only))
    if unique < gain+only-a:
        raise ValueError("contradictory unique wins")
    essential = count(raw["essential"], unique)
    return dict(n=n, model=a, frozen=b, gains=gain, losses=loss, **rules,
                rule_union=union, only=only, missed=missed, unique=unique,
                essential=essential)


def difference(n, only, missed):
    """Paired difference and approximate uncertainty for independent episodes."""
    mean = (only-missed)/n
    variance = max(0., (only+missed)/n-mean**2)
    err = 1.96*sqrt(variance/(n-1)) if n > 1 else None
    return dict(points=round(100*mean, 4),
                descriptive_halfwidth_points=None if err is None else round(100*err, 4))


def summarize(stream):
    seen = set()
    indices = []
    groups = {"fit": [], "test": []}
    for line in stream:
        row = json.loads(line)
        if "blind" not in row:
            continue
        k = row["index"]
        if type(k) is not int or (indices and k <= indices[-1]):
            raise ValueError("non-increasing milestone")
        indices.append(k)
        for domain, results in groups.items():
            entry = row["blind"][domain]
            seed = entry["seed"]
            if type(seed) is not int or seed in seen or entry["hard"] is not (domain == "test"):
                raise ValueError("reused evaluation seed or wrong split")
            seen.add(seed)
            results.append(audit_row(entry))
    if not indices:
        raise ValueError("no blind checkpoints")
    summary = {}
    for domain, results in groups.items():
        item = {key: sum(r[key] for r in results) for key in results[0]}
        item["ahead_of_each_rule"] = sum(
            r["model"] > max(r[k] for k in ("balance", "forecast", "reactive"))
            for r in results)
        item["vs_frozen"] = difference(item["n"], item["gains"], item["losses"])
        item["vs_union"] = difference(item["n"], item["only"], item["missed"])
        summary[domain] = item
    return dict(milestones=indices, totals=summary,
                last={k: v[-1] for k, v in groups.items()})


def replay(fit, report, index, directory):
    """Validate recorded actions with the frozen simulator and rule policies."""
    result = {}
    for split in ("fit", "test"):
        record = report[split]
        totals = audit_row(record)
        if record["hard"] is not (split == "test"):
            raise ValueError("invalid split")
        if record["seed"] != 94000000 + 2*index + int(record["hard"]):
            raise ValueError("wrong seed for checkpoint")
        case = sim.prepare(fit[split], totals["n"], record["seed"], record["hard"])
        with np.load(directory/f"blind-{index}-{split}.npz", allow_pickle=False) as z:
            actions = z["actions"]
            if actions.shape != (len(case[-1]), totals["n"]):
                raise ValueError("action dimensions")
            for k in ("base", "trained", "rule_union", "pairs"):
                if z[k].shape != (totals["n"],) or z[k].dtype.kind != "b":
                    raise ValueError("invalid outcome vectors")
            end = env.replay(case, actions)
            model = sim.score(end)
            rules = {k: sim.score(v) for k, v in env.grade(case).items()}
            union = np.logical_or.reduce(list(rules.values()))
            essential, _ = env.ablate(case, actions, model)
            for key, v in (("trained", model), ("rule_union", union), ("pairs", essential)):
                if not np.array_equal(z[key], v):
                    raise ValueError(f"{split} {key} mismatch")
            unique = model & ~union & ~z["base"]
            counts = dict(model=model, frozen=z["base"], gains=model & ~z["base"],
                          losses=~model & z["base"], only=model & ~union,
                          missed=~model & union, unique=unique,
                          essential=essential & unique, **rules)
            if any(int(v.sum()) != totals[k] for k, v in counts.items()):
                raise ValueError("summary/trajectory mismatch")
            result[split] = dict(replayed=len(model), decisions=int(actions.size),
                                 successes=int(model.sum()), unique=int(unique.sum()))
    return result


def main():
    cmd = argparse.ArgumentParser()
    sub = cmd.add_subparsers(dest="command", required=True)
    summary = sub.add_parser("summary")
    summary.add_argument("history", type=Path)
    check = sub.add_parser("replay")
    check.add_argument("fit", type=Path)
    check.add_argument("directory", type=Path)
    check.add_argument("index", type=int)
    args = cmd.parse_args()
    if args.command == "summary":
        with args.history.open(encoding="utf-8-sig") as f:
            result = summarize(f)
    else:
        path = args.directory/f"blind-{args.index}.json"
        result = replay(json.loads(args.fit.read_bytes()), json.loads(path.read_bytes()),
                        args.index, args.directory)
    print(json.dumps(result, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
