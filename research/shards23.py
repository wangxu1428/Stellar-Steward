"""CPU scheduling ablation for independent fixed-quote campaign panels.

The three controllers run in separate simulations. Grouping them is a test of
independent work, not an inference about who belongs to a shared game market.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np

from . import linked22, replay22
from .month23 import Monthly


ARMS = ('native', 'rule18', 'gpu18')
MODES = ('serial', 'threads2', 'threads3', 'batch')


def panels(rows, months=120):
    """Time-major, then controller, then country. Never merge equal numeric IDs."""
    groups = {}
    for (arm, month, cid), data in rows:
        if arm not in ARMS or not 0 <= month < months:
            raise ValueError("out of scope")
        groups.setdefault((arm, month), []).append(((arm, cid), data))
    frames = []
    for month in range(months):
        frame = []
        for arm in ARMS:
            group = groups.get((arm, month))
            if not group:
                raise ValueError("missing group")
            ids, x = replay22.pack(sorted(group, key=lambda pair: pair[0]))
            if len(ids) != len(set(ids)) or (month and ids != frames[0][len(frame)][0]):
                raise ValueError("ambiguous or changed cohort")
            for a in x.values():
                a.flags.writeable = False
            frame.append((ids, x))
        frames.append(frame)
    return frames


def combine(frame):
    ids = [key for keys, _ in frame for key in keys]
    return ids, {k: np.concatenate([x[k] for _, x in frame]) for k in linked22.FIELDS}


def _advance(previous, part):
    ids, x = part
    if previous is None:
        return Monthly(linked22.Planner(), ids, x)
    previous.settle(ids, x)
    return previous


def run(frames, mode, *, verify=False):
    """One persistent pool per run. Each month has a publication barrier."""
    if mode not in MODES or not frames:
        raise ValueError("invalid replay")
    workers = {'threads2': 2, 'threads3': 3}.get(mode)
    caches = [None] * (1 if mode == 'batch' else len(ARMS))
    output = []
    oracle = linked22.Planner() if verify else None
    with (ThreadPoolExecutor(workers) if workers else nullcontext()) as pool:
        for frame in frames:
            parts = [combine(frame)] if mode == 'batch' else frame
            # map returns in input order even when the workers finish out of order.
            dispatch = pool.map if pool else map
            caches = list(dispatch(_advance, caches, parts))
            if verify:
                start = 0
                for i, (ids, x) in enumerate(frame):
                    cache = caches[0 if mode == 'batch' else i]
                    rows = slice(start, start + len(ids))
                    if tuple(ids) != cache.ids[rows]:
                        raise ArithmeticError("wrong publication order")
                    state = {k: v[rows] for k, v in cache._state.items()}
                    replay22.check(state, oracle.full(x))
                    if mode == 'batch':
                        start += len(ids)
            actions = [replay22.actions(c._state) for c in caches]
            output.append(actions[0] if len(actions) == 1 else np.concatenate(actions))
    return np.stack(output)


def benchmark(profiles):
    frames = panels(replay22.observations(profiles)[0])
    sizes = [len(ids) for ids, _ in frames[0]]
    if sizes != [11, 11, 11]:
        raise ValueError("expected three 11-country panels")
    samples = {k: [] for k in MODES}
    reference = None
    # First warmup checks every node and input at each month using a fresh
    # per-controller full computation. Exclude these checks from the timer.
    for i in range(8):
        sequence = MODES if i % 2 == 0 else MODES[::-1]
        for mode in sequence:
            start = perf_counter()
            result = run(frames, mode, verify=i == 0)
            elapsed = perf_counter() - start
            if reference is None:
                reference = result
            np.testing.assert_array_equal(result, reference)
            if i >= 2:
                samples[mode].append(elapsed)
    timing = {k: median(v) for k, v in samples.items()}
    n = sum(sizes) * len(frames)
    return dict(arms=ARMS, sizes=sizes, months=len(frames), rows=n,
                checked_nodes=list(linked22.DEPS), checks_per_mode=len(frames)*len(ARMS),
                warmups=2, repeats=6, seconds=samples, median_seconds=timing,
                ratio={k: timing['serial'] / v for k, v in timing.items()},
                rows_per_second={k: n / v for k, v in timing.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('profiles', nargs=3, type=Path)
    print(json.dumps(benchmark(parser.parse_args().profiles), indent=2, allow_nan=False))
