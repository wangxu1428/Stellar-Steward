"""Compare independent planner input copies with per-month immutable CPU inputs.

python -B -m research.frozen23 NATIVE RULE LEARNED

The caller must own a stable input during capture. All branches still recompute
every node and all 27 portfolios. No decisions, balances or future rows are reused.
"""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import tracemalloc

import numpy as np

from . import linked22 as l, replay22 as replay


# Whole-field restrictions with no need to mutate the source arrays.
POLICIES = {
    'baseline': {},
    'no_market': {'cap': 0},
    'no_staff': {'jobs': 0},
    'no_build': {'sites': 0},
    'no_ships': {'target': 0},
    'mobilize': {'target': 2},
}


def _immutable(array):
    # flags.writeable alone can be re-enabled on an owning NumPy array.
    return np.frombuffer(array.tobytes(), dtype=np.int64).reshape(array.shape)


def _overrides(data, name):
    return {key: np.full(data[key].shape, value, dtype=np.int64)
            for key, value in POLICIES[name].items()}


class FrozenMonth:
    """A single, detached CPU input. Never retain computed state between forks."""

    def __init__(self, planner, raw):
        if planner.xp is not np:
            raise ValueError('CPU only')
        self._base = {k: _immutable(v) for k, v in planner.inputs(raw).items()}

    def fork(self, name):
        # Even array shape and dtype metadata must be isolated between readers.
        result = {k: v.view() for k, v in self._base.items()}
        for key, value in _overrides(self._base, name).items():
            if not ((value >= 0) & (value <= l.LIMIT[key])).all():
                raise ValueError('Invalid policy')
            result[key] = _immutable(value)
        return result


def prepare(planner, raw, shared):
    if shared:
        batch = FrozenMonth(planner, raw)
        return [batch.fork(name) for name in POLICIES]
    return [planner.inputs({**raw, **_overrides(raw, name)}) for name in POLICIES]


def payload(states):
    """Count aliased inputs once, excluding ndarray headers and Python objects."""
    seen = {}
    for state in states:
        for a in state.values():
            owner = a
            while isinstance(owner, np.ndarray) and owner.base is not None:
                owner = owner.base
            seen[id(owner)] = a.nbytes
    return sum(seen.values())


def evaluate(planner, inputs):
    # Consume branches serially so neither experiment retains trajectory arrays.
    return np.stack([replay.actions(planner._recompute(dict(branch))) for branch in inputs])


def _memory(planner, raw, shared):
    tracemalloc.start()
    try:
        states = prepare(planner, raw, shared)
        prep = tracemalloc.get_traced_memory()[1]
        evaluate(planner, states)
        peak = tracemalloc.get_traced_memory()[1]
        return dict(payload_bytes=payload(states), prepare_peak_bytes=prep,
                    end_to_end_peak_bytes=peak)
    finally:
        tracemalloc.stop()


def benchmark(profiles, repeats=4):
    if repeats < 3:
        raise ValueError('Need repeated timings')
    rows, _, _ = replay.observations(profiles)
    months = {}
    for (arm, month, cid), item in rows:
        months.setdefault(month, []).append(((arm, cid), item))
    frames = []
    for month in sorted(months):
        ids, raw = replay.pack(months[month])
        if len(set(ids)) != len(ids):
            raise ValueError('Duplicate country within controller and month')
        frames.append(raw)
    p = l.Planner()
    differences = {name: 0 for name in POLICIES}
    expected = []
    # Untimed warm-up. Compare every intermediate, including losing portfolios.
    for raw in frames:
        forks = prepare(p, raw, True)
        outputs = []
        for name, branch in zip(POLICIES, forks):
            truth = p.full({**raw, **_overrides(raw, name)})
            replay.check(p._recompute(branch), truth)
            outputs.append(replay.actions(truth))
            differences[name] += int((outputs[-1] != outputs[0]).any(axis=1).sum())
        expected.append(np.stack(outputs))

    result = {}
    for kind, shared in [('independent', False), ('frozen', True)]:
        result[kind] = dict(prepare_ms=[], total_ms=[], memory=_memory(p, frames[0], shared))
    # Interleave the order per month. Exclude decoding and parity comparisons.
    for repeat in range(repeats):
        totals = {k: [0, 0] for k in result}
        for i, raw in enumerate(frames):
            for kind in list(result)[::1 if (repeat + i) % 2 else -1]:
                start = perf_counter_ns()
                inputs = prepare(p, raw, kind == 'frozen')
                prepared = perf_counter_ns()
                output = evaluate(p, inputs)
                del inputs
                end = perf_counter_ns()
                if not np.array_equal(output, expected[i]):
                    raise ArithmeticError('Different actions')
                totals[kind][0] += prepared - start
                totals[kind][1] += end - start
        for kind, (prep, total) in totals.items():
            result[kind]['prepare_ms'].append(prep / 1e6)
            result[kind]['total_ms'].append(total / 1e6)
    for item in result.values():
        item['median_prepare_ms'] = median(item['prepare_ms'])
        item['median_total_ms'] = median(item['total_ms'])
    return dict(rows=len(rows), months=len(frames), policies=len(POLICIES),
                candidates=len(rows)*len(POLICIES)*len(l.PLANS), repeats=repeats,
                changed_actions=differences, measurements=result,
                memory_scope='first month tracemalloc peak, raw and planner excluded',
                memory_rows=len(frames[0]['stock']), build='4.6.2')


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('profiles', type=Path, nargs=3)
    cli.add_argument('--repeats', type=int, default=4)
    print(json.dumps(benchmark(**vars(cli.parse_args())), allow_nan=False))
