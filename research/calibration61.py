"""Estimate a five-year war transition prior, withholding all later snapshots."""

import argparse
import csv
import json
from itertools import combinations
from pathlib import Path


def estimate(path, cut=2280):
    frames = {}
    blocks = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row["regular"] != "True":
                continue
            date = row["date"]
            blocks[date] = row["episode"]
            seats = frames.setdefault(date, {})
            if row["flag"] in seats:
                raise ValueError("duplicate seat")
            seats[row["flag"]] = set(row["at_war_with"].split())
    # An entire source period with an empty relation channel is uninformative.
    usable = {blocks[k] for k, v in frames.items() if any(v.values())}
    counts = [[[0, 0], [0, 0]] for _ in range(2)]
    dropped = 0
    for date, seats in frames.items():
        year = int(date[:4])
        end = str(year + 5) + date[4:]
        if blocks[date] not in usable or blocks.get(end) != blocks[date]:
            continue
        future = frames.get(end)
        if not future or year < cut <= year + 5:
            continue
        for i, j in combinations(sorted(seats.keys() & future.keys()), 2):
            flags = [(i in f[j], j in f[i]) for f in (seats, future)]
            if any(a != b for a, b in flags):
                dropped += 1
                continue
            counts[int(year >= cut)][int(flags[0][0])][int(flags[1][0])] += 1
    fit, test = counts
    if any(not sum(c) for c in fit) or not sum(map(sum, test)):
        raise ValueError("insufficient history on either side of split")
    p = [(yes + 1) / (no + yes + 2) for no, yes in fit]

    def brier(q):
        return sum(
            no * v**2 + yes * (1 - v) ** 2 for (no, yes), v in zip(test, q)
        ) / sum(map(sum, test))

    return dict(
        frames=len(frames),
        excluded_blocks=sorted(set(blocks.values()) - usable),
        skipped_asymmetric=dropped,
        fit=fit,
        holdout=test,
        cut=cut,
        start_continue_bp=[round(v * 10000) for v in p],
        brier=brier(p),
        persistence=brier([0, 1]),
        constant=brier([sum(c[1] for c in fit) / sum(map(sum, fit))] * 2),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("timeline")
    parser.add_argument("--cut", type=int, default=2280)
    a = parser.parse_args()
    print(json.dumps(estimate(a.timeline, a.cut), indent=2))
