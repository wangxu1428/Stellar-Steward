"""Portable CPU scaling probe. Run python -B -m research.cpu_batch15.

Includes worker startup, scenario generation, ledger evaluation and hashing.
Equal digests verify reproducibility across worker counts, not game accuracy.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
from itertools import islice
import json
from multiprocessing import get_context
import platform
import statistics
import struct
import time

if __package__:
    from . import ledger14
else:
    import ledger14


def shard(job):
    index, count, seed = job
    # The generator always starts with the same boundary examples.
    skip = len(ledger14.traps()) if index else 0
    rows = ledger14.scenarios(count + skip, seed + index)
    pack = struct.Struct(f"<{ledger14.WIDTH + ledger14.OUT}q").pack
    digest = hashlib.sha256()
    seen = 0
    for row in islice(rows, skip, None):
        digest.update(pack(*row, *ledger14._reference(row)))
        seen += 1
    if seen != count:
        raise RuntimeError(f"shard {index} returned {seen} of {count} cases")
    return digest.digest()


def measure(jobs, workers):
    start = time.perf_counter()
    digest = hashlib.sha256()
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
        for result in pool.map(shard, jobs):
            digest.update(result)
    return digest.hexdigest(), time.perf_counter() - start


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", nargs="+", type=int, default=[1, 2, 4, 8])
    parser.add_argument("--shards", type=int, default=32)
    parser.add_argument("--size", type=int, default=1024)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--seed", type=int, default=ledger14.SEED)
    args = parser.parse_args()
    if min(args.size, args.repeats, *args.workers) < 1 or max(args.workers) > args.shards:
        parser.error("positive size and repeats required, workers must be in [1, shards]")
    if len(set(args.workers)) != len(args.workers) or args.workers[0] != 1:
        parser.error("use distinct worker counts starting with 1")
    jobs = [(i, args.size, args.seed) for i in range(args.shards)]
    cases = args.shards * args.size
    samples = {w: [] for w in args.workers}
    expected = None
    for repeat in range(args.repeats):
        for w in args.workers[::1 if repeat % 2 == 0 else -1]:
            result, elapsed = measure(jobs, w)
            if expected is None:
                expected = result
            if result != expected:
                raise RuntimeError(f"result mismatch at repeat {repeat + 1}, workers {w}")
            samples[w].append(elapsed)
    baseline = statistics.median(samples[1])
    metrics = []
    for w, times in samples.items():
        median = statistics.median(times)
        metrics.append(dict(workers=w, seconds=[round(t, 4) for t in times],
                            median_seconds=round(median, 4), cases_per_second=round(cases / median),
                            speedup=round(baseline / median, 3)))
    print(json.dumps(dict(probe="ledger14-cpu", python=platform.python_version(),
                          system=platform.system(), config=vars(args), cases_per_run=cases,
                          sha256=expected, metrics=metrics), indent=2))


if __name__ == "__main__":
    main()
