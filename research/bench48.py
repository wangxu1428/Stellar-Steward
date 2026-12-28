"""Single-process CPU regression benchmark for 20-year decisions and training labels."""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from types import FunctionType

import numpy as np
from . import dynamic28 as d


def reference_pick(view, orders):
    prefer = orders >= 2
    card = np.zeros_like(orders)
    for x, y in ((2, 16), (1, 4), (16, 8), (4, 2), (8, 1)):
        bit = np.where(prefer, y, x)
        card = np.where((card == 0) & ((view.cards & bit) != 0), bit, card)
    return card


def baseline():
    # Give the reference its own global bindings. Never patch a running simulation.
    scope = dict(vars(d), pick=reference_pick)
    for name in ('advance', 'play', 'counterfactual'):
        f = getattr(d, name)
        copy = FunctionType(f.__code__, scope, name, f.__defaults__)
        copy.__kwdefaults__ = f.__kwdefaults__
        scope[name] = copy
    return scope


def same(a, b):
    if isinstance(a, (list, tuple)):
        for x, y in zip(a, b, strict=True):
            same(x, y)
    else:
        np.testing.assert_array_equal(a, b, strict=True)


def timed(before, after, units, repeats):
    same(before(), after())
    samples = [[], []]
    for r in range(repeats):
        for i in (r % 2, 1 - r % 2):
            f = (before, after)[i]
            start = perf_counter_ns()
            f()
            samples[i].append(perf_counter_ns() - start)
    old, new = map(median, samples)
    return dict(reference_ms=round(old/1e6, 4), candidate_ms=round(new/1e6, 4),
                speedup=round(old/new, 3), units_per_s=round(units*1e9/new),
                paired_wins=sum(a > b for a, b in zip(*samples)))


def run(fit, n, seed, hard, repeats):
    case = d.prepare(fit, n, seed, hard)
    old = baseline()
    a = old['play'](case, d.forecast, True)
    b = d.play(case, d.forecast, True)
    same(a, b)
    s, history = b
    views = [v for v, _ in history]
    ids = np.arange(n)
    for i in range(len(history)):
        same(old['counterfactual'](case, history, i, ids[:128]),
             d.counterfactual(case, history, i, ids[:128]))
    return dict(n=n, seed=seed, hard=hard, repeats=repeats, windows=len(views),
        passed=int(d.score(s).sum()),
        pick=timed(lambda: [reference_pick(v, u) for v, u in history],
                   lambda: [d.pick(v, u) for v, u in history], n*len(views), repeats),
        campaign=timed(lambda: old['play'](case, d.forecast),
                       lambda: d.play(case, d.forecast), n, repeats),
        labels=timed(lambda: old['counterfactual'](case, history, 0, ids),
                     lambda: d.counterfactual(case, history, 0, ids), n*4, repeats))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--fit', type=Path, help='Optional aggregate calibration JSON')
    parser.add_argument('--n', type=int, default=4096)
    parser.add_argument('--repeats', type=int, default=7)
    args = parser.parse_args()
    if args.n < 1 or args.repeats < 1:
        parser.error('n and repeats must be positive')
    if args.fit:
        info = json.loads(args.fit.read_bytes())
        fit = info.get('fit', info)
    else:
        fit = dict(offers={str(i): 1 for i in range(32)}, changes=32, war_span=[35],
                   gross_use=45, gap=22, alloy=28, science=126)
    for seed in (17, 29, 61):
        print(json.dumps(run(fit, args.n, seed, seed != 17, args.repeats)))
