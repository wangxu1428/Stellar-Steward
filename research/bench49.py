"""Measure compiled policy inference, shared initial state and frozen-prefix storage."""
import argparse
from itertools import permutations
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import numpy as np
from . import dynamic28 as sim, search49, compile49
from . import league49
from .shared32 import FrozenBatch


def compare_functions(funcs, repeats, units):
    names = tuple(funcs)
    orders = list(permutations(names))
    samples = {k: [] for k in names}
    for key in names:
        funcs[key]()
    for i in range(repeats):
        for key in orders[i % len(orders)]:
            start = perf_counter_ns()
            funcs[key]()
            samples[key].append(perf_counter_ns()-start)
    baseline = samples[names[0]]
    return {key:dict(median_ms=median(times)/1e6, speedup=median(baseline)/median(times),
                     paired_faster=sum(x<y for x,y in zip(times,baseline)),
                     units_s=round(1e9*units/median(times))) for key,times in samples.items()}


def replay(cfg, model, n, seed, repeats, hard):
    case = sim.prepare(cfg, n, seed, hard)
    start = perf_counter_ns()
    models = dict(reference=model, table=compile49.Compiled(model, sparse=False),
                  sparse=compile49.Compiled(model))
    for compiler in list(models.values())[1:]:
        for t in case[-1]:
            compiler._table(240-t)
    compile_ns = perf_counter_ns()-start
    state, history = sim.play(case, model, True)
    for variant in list(models.values())[1:]:
        for view, act in history:
            np.testing.assert_array_equal(variant(view), act, strict=True)
        result, other = sim.play(case, variant, True)
        for x, y in zip(result, state, strict=True):
            np.testing.assert_array_equal(x, y, strict=True)
        for (_, a), (_, b) in zip(history, other, strict=True):
            np.testing.assert_array_equal(a, b, strict=True)
    action_count = n*len(history)
    steps = {key: (lambda p=p: [p(v) for v, _ in history]) for key,p in models.items()}
    rollout = {key: (lambda p=p: sim.play(case,p)) for key,p in models.items()}
    distinct = sum(int(compile49._DISTINCT[v.cards & 31].sum()) for v,_ in history)
    per_step = compare_functions(steps, repeats, action_count)
    total = compare_functions(rollout, repeats, n)
    return dict(seed=seed, n=n, hard=hard, actions=action_count, different_offers=distinct,
                setup_both_ms=compile_ns/1e6, matches=True, repeats=repeats,
                inference=per_step, campaign=total)


def prefix_check():
    # Byte identity, including the sign of zero, is required for reuse.
    rng = np.random.default_rng(9201)
    data = rng.normal(size=(64, 96, 128)).astype(np.float16)
    data[:, :64] = data[0, :64]
    shared = FrozenBatch(data, 64)
    order = rng.integers(0, len(data), len(data))
    if data[order].tobytes() != shared.gather(order).tobytes():
        raise ArithmeticError("prefix mismatch")
    data[1, 0, 0] = data[0, 0, 0] + 2.
    if FrozenBatch(data, 64).nbytes != data.nbytes:
        raise ArithmeticError("changed prefix was reused")
    return dict(synthetic=True, full_bytes=data.nbytes, stored_bytes=shared.nbytes)


def run(source, model_path, n=4096, repeats=12):
    if n < 1 or repeats < 1:
        raise ValueError("positive batch and repetitions required")
    model = search49.Policy.load(model_path)
    info = json.loads(source.read_bytes())
    rows = []
    for k, (name, hard) in enumerate([("fit", False), ("fit", True), ("test", True)]):
        cfg = league49.scenario(info[name])
        rows.append(replay(cfg, model, n, 715020+k, repeats, hard))
    return dict(benchmarks=rows, frozen_prefix=prefix_check())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--n", type=int, default=4096)
    parser.add_argument("--repeats", type=int, default=12)
    args = parser.parse_args()
    result = run(args.source, args.model, args.n, args.repeats)
    league49.write(args.target, result)
    for part in ("inference", "campaign"):
        print(part, {k: round(median(row[part][k]["speedup"]
                                    for row in result["benchmarks"]), 3)
                     for k in ("table", "sparse")})
