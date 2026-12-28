"""A/B continuous settlement and optional latency sampling on paired local logs."""
import argparse
from collections import Counter, deque
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import numpy as np
from . import replay22, linked22 as link
from .month23 import Monthly, _settlement


class TickWindow:
    """One caller-owned fixed-size window. Report off the timed path."""
    def __init__(self, size=512):
        if type(size) is not int or size < 1:
            raise ValueError('Invalid window')
        self.samples = deque(maxlen=size)

    def record(self, ns):
        if ns < 0:
            raise ValueError('Clock reversed')
        self.samples.append(ns)

    def report(self):
        if not self.samples:
            return {}
        values = np.percentile(self.samples, [50, 95, 99], method='higher')
        return dict(n=len(self.samples), p50_us=float(values[0]/1000),
                    p95_us=float(values[1]/1000), p99_us=float(values[2]/1000))


def cohorts(rows):
    groups = {}
    for (arm, month, cid), row in rows:
        groups.setdefault(arm, {}).setdefault(month, []).append((cid, row))
    sequences = []
    for arm, months in sorted(groups.items()):
        if sorted(months) != list(range(120)):
            raise ValueError("Missing month")
        series = [replay22.pack(sorted(months[i])) for i in range(120)]
        if any(len(ids) != 11 or ids != series[0][0] for ids, _ in series):
            raise ValueError("Changed cohort")
        sequences.append(series)
    if len(sequences) != 3:
        raise ValueError("Missing arm")
    return sequences


def sweep(p, sequences, variant, *, verify=False):
    window = TickWindow()
    transitions = Counter()
    edits = Counter()
    for frames in sequences:
        ids, x = frames[0]
        cache = Monthly(p, ids, x)
        previous = x
        for ids, x in frames[1:]:
            if variant == 'rebuild':
                state = p.inputs(x)
                for stage in ('staff', 'construction', 'reinforce', 'flow'):
                    state[stage] = getattr(p, stage)(*(state[k] for k in link.DEPS[stage]))
                _settlement(p, state)
                state['choice'] = p.choice(*(state[k] for k in link.DEPS['choice']))
            elif variant == 'full':
                state = p.full(x)
            else:
                if variant == 'old':
                    cache.update(ids, x)
                elif variant == 'sample':
                    start = perf_counter_ns()
                    cache.settle(ids, x)
                    window.record(perf_counter_ns()-start)
                elif variant in ('shift', 'packed'):
                    cache.settle(ids, x, packed=variant == 'packed')
                else:
                    raise ValueError(variant)
                state = cache._state
            if verify:
                replay22.check(state, p.full(x))
                transitions[variant if variant in ('full', 'rebuild') else cache.mode] += 1
                for k in link.FIELDS:
                    edits[k] += int(np.count_nonzero((previous[k] != x[k]).any(1)))
                previous = x
    return window, dict(transitions), dict(edits)


def benchmark(profiles, repeats=8):
    if repeats < 3:
        raise ValueError('Insufficient rounds')
    groups = cohorts(replay22.observations(profiles)[0])
    p = link.Planner()
    methods = ['full', 'old', 'shift', 'packed', 'sample', 'rebuild']
    times = {m: [] for m in methods}
    checked = {}
    for m in methods[1:]:
        _, checked[m], edits = sweep(p, groups, m, verify=True)
    latency = []
    for i in range(repeats+2):
        pivot = i % len(methods)
        for m in methods[pivot:] + methods[:pivot]:
            start = perf_counter_ns()
            window, _, _ = sweep(p, groups, m)
            elapsed = (perf_counter_ns()-start)/1e6
            if i >= 2:
                times[m].append(elapsed)
                if m == 'sample':
                    latency.append(window.report())
    return dict(median_ms={m: median(t) for m, t in times.items()},
                times_ms=times, windows=latency, verified=checked, changed_rows=edits)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('profiles', nargs=3, type=Path)
    parser.add_argument('--repeats', type=int, default=8)
    print(json.dumps(benchmark(**vars(parser.parse_args())), allow_nan=False))
