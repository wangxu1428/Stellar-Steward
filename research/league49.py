"""Train and audit NumPy policies on the same synthetic decision tapes.

The champion is selected on validation episodes. Evaluation tapes are generated
only after that selection and after on-disk checkpoints have been verified.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter
import numpy as np

from . import cpu49, dynamic28 as sim, search49, tools32
from .audit49 import difference


RULES = {"balance": sim.balance, "forecast": sim.forecast, "reactive": sim.reactive}
SEEDS = (490001, 491001, 492001)
_MASKS = frozenset(map(str, range(32)))


def scenario(raw):
    if not isinstance(raw, dict) or not set(('offers', 'changes', 'gap', 'gross_use',
                                            'alloy', 'science', 'war_span')).issubset(raw):
        raise ValueError("incomplete environment")
    values = raw["offers"]
    if not isinstance(values, dict) or not values:
        raise ValueError("empty menu frequencies")
    if any(k not in _MASKS or type(v) is not int or v < 0
           for k, v in values.items()):
        raise ValueError("invalid menu frequencies")
    if type(raw["changes"]) is not int or not 0 < sum(values.values()) == raw["changes"]:
        raise ValueError("inconsistent menu count")
    cfg = {k: raw[k] for k in ("offers", "changes", "gap", "gross_use", "alloy", "science", "war_span")}
    if type(cfg["gap"]) not in (float, int) or cfg["gap"] not in range(1, 61):
        raise ValueError("invalid gap")
    if not isinstance(cfg["war_span"], list) or not cfg["war_span"]:
        raise ValueError("missing war observations")
    for x in [cfg["gross_use"], cfg["alloy"], cfg["science"], *cfg["war_span"]]:
        if type(x) not in (int, float) or not math.isfinite(x) or not 0 <= x <= 1_000_000:
            raise ValueError("invalid environmental measurements")
    return cfg


def outcome(case, policy):
    start = perf_counter()
    state, _ = sim.play(case, policy)
    elapsed = perf_counter() - start
    mask = sim.score(state)
    return mask, dict(tools32.record(state), seconds=elapsed,
                      decisions_per_second=round(len(mask)*len(case[2])/elapsed))


def compare(case, policies):
    masks, scores = {}, {}
    for name, policy in policies.items():
        masks[name], scores[name] = outcome(case, policy)
    strongest = max(RULES, key=lambda k: scores[k]['success'])
    union = np.logical_or.reduce([masks[k] for k in RULES])
    for name, mask in masks.items():
        base = masks[strongest]
        only = int(np.count_nonzero(mask & ~base))
        lost = int(np.count_nonzero(base & ~mask))
        scores[name].update(only=only, lost=lost, only_vs_union=int((mask & ~union).sum()),
                            lost_vs_union=int((~mask & union).sum()),
                            **difference(len(mask), only, lost))
    return dict(scores=scores, strongest_rule=strongest, rule_union=int(union.sum()))


def _trial(train, dest, seed, size, rounds, pop):
    result = {}
    models = {}
    case = sim.prepare(train, size, seed+300)
    start = perf_counter()
    model, stats = cpu49.fit(case, seed+301)
    elapsed = perf_counter()-start
    path = dest/f'linear-{seed}.npz'
    model.save(path)
    restored = cpu49.Policy.load(path)
    np.testing.assert_array_equal(model.weights, restored.weights)
    models[path.stem] = restored
    result[path.stem] = dict(stats, seconds=elapsed, labels_per_second=round(stats["samples"]*4/elapsed))
    for name, fraction in (('search', 0.), ('replay', .125)):
        start = perf_counter()
        candidate, info = search49.train(train, seed, size, rounds, pop, fraction)
        elapsed = perf_counter()-start
        path = dest/f'{name}-{seed}.json'
        candidate.save(path)
        restored = search49.Policy.load(path)
        np.testing.assert_array_equal(candidate.w, restored.w)
        if candidate.window != restored.window:
            raise ValueError("restored policy window mismatch")
        models[path.stem] = restored
        result[path.stem] = dict(info, seconds=elapsed, episodes_per_second=round(info["episodes"]/elapsed))
    for key in models:
        path = dest/(key+('.npz' if key.startswith('linear-') else '.json'))
        result[key]['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    return models, result


def validate(train, policies, n):
    rows = {}
    for hard in (False, True):
        sample = sim.prepare(train, n, 573101+int(hard), hard)
        rows["stress" if hard else "normal"] = compare(sample, policies)
    # Same selection criterion for fixed and learned policies. A tie favors the
    # earlier registered policy. Do not interpret a selection as live clearance.
    def rank(key):
        arms = [v["scores"][key] for v in rows.values()]
        return (min(s["points"] for s in arms), sum(s["success"] for s in arms),
                sum(s["utility"] for s in arms), -sum(s["short"] for s in arms))
    return max(policies, key=rank), rows


def run(source, destination, *, quick=False):
    raw = source.read_bytes()
    data = json.loads(raw)
    train = scenario(data["fit"])
    size, rounds, pop, val_n, test_n = ((128, 4, 8, 512, 1024) if quick
                                       else (768, 16, 24, 4096, 16384))
    destination.mkdir(parents=True, exist_ok=False)
    policies = dict(RULES, initial=search49.Policy(search49.START, int(train['gap'])))
    training = {}
    for seed in SEEDS[:1] if quick else SEEDS:
        group, details = _trial(train, destination, seed, size, rounds, pop)
        policies.update(group)
        training.update(details)

    chosen, validation = validate(train, policies, val_n)
    plan = dict(quick=quick, selected=chosen, validation=validation, training=training,
                source_sha256=hashlib.sha256(raw).hexdigest(),
                selection_metric="worst normal/stress paired gain, then wins, utility, shortage")
    write(destination/"selection.json", plan)
    # Neither domain shift nor the test seed is used for model selection.
    shifted = scenario(data["test"])
    tests = {}
    for i, (name, cfg, hard) in enumerate([
        ("normal", train, False), ("stress", train, True),
        ("transfer", shifted, False), ("transfer_stress", shifted, True)
    ]):
        seed = 679041+i
        case = sim.prepare(cfg, test_n, seed, hard)
        tests[name] = dict(compare(case, policies), seed=seed, windows=len(case[2]))
    passes = []
    for row in tests.values():
        selected = row["scores"][chosen]
        passes.append(selected["points"] > selected["descriptive_halfwidth_points"])
    result = dict(plan, tests=tests, ahead_all_by_descriptive_margin=all(passes),
                  live_approved=False)
    write(destination/"report.json", result)
    return result


def write(file, data):
    with file.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, indent=2)


def summary(report):
    selected = report["selected"]
    return dict(selected=selected,
                tests={k: dict(n=t["scores"][selected]["n"],
                    success=t["scores"][selected]["success"],
                    rule=t["strongest_rule"], rule_success=t["scores"][t["strongest_rule"]]["success"],
                    points=t["scores"][selected]["points"])
                    for k, t in report["tests"].items()},
                live_approved=False)


if __name__ == '__main__':
    cmd = argparse.ArgumentParser()
    cmd.add_argument('source', type=Path)
    cmd.add_argument('destination', type=Path)
    cmd.add_argument('--quick', action='store_true', help='One small smoke trial, not the release benchmark')
    args = cmd.parse_args()
    print(json.dumps(summary(run(args.source, args.destination, quick=args.quick)), allow_nan=False))
