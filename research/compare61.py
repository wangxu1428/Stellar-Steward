"""Paired focal outcomes without scoring a live crisis as a regular win."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


def compare(data):
    groups = defaultdict(dict)
    counts = Counter()
    final = Counter()
    pairs = defaultdict(Counter)
    styles = Counter()
    seen = set()
    for r in data["records"]:
        key = (r["seed"], r["scenario"], r["focal"])
        policy = r["controller"]
        if policy in groups[key]:
            raise ValueError("duplicate intervention")
        if r["winners"] and r["end"] in {"unresolved", "extinction", "running"}:
            raise ValueError("spurious win")
        if r["end"] == "running":
            raise ValueError("unfinished row")
        groups[key][policy] = r
        seen.add(policy)
        end = r["end"]
        if end == "special":
            if len(r["winners"]) != 1:
                raise ValueError("special winner missing")
            i = r["winners"][0]
            route = r["route"][i]
            if route not in (1, 2, 3) or r["stage"][i] != (0, 4, 2, 5)[route]:
                raise ValueError("premature special win")
            end = data["routes"][route]
        final[end] += 1
        if r["scenario"] == "open":
            styles[end] += 1
        if r["winners"] == [r["focal"]]:
            counts[policy] += 1
    for key, rows in groups.items():
        if set(rows) != seen or "baseline" not in rows:
            raise ValueError("missing pair")
        ref = rows["baseline"]
        if any(
            (r["scale"], r["styles"]) != (ref["scale"], ref["styles"])
            for r in rows.values()
        ):
            raise ValueError("unmatched policies")
        if "network" not in rows:
            continue
        for policy, other in rows.items():
            if policy == "network":
                continue
            a, b = rows["network"], other
            for part in ("all", key[1]):
                table = pairs[part + " vs " + policy]
                table["pairs"] += 1
                if a["end"] in {"tie", "unresolved"} or b["end"] in {
                    "tie",
                    "unresolved",
                }:
                    table["uncertain"] += 1
                    continue
                tag = (a["focal"] in a["winners"], b["focal"] in b["winners"])
                table[
                    {
                        (True, False): "network_only",
                        (False, True): "other_only",
                        (False, False): "neither",
                        (True, True): "both",
                    }[tag]
                ] += 1
    return dict(
        seeds=len({k[0] for k in groups}),
        matched_sets=len(groups),
        ends=final,
        open_ends=styles,
        focal_sole_wins=counts,
        paired=pairs,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("path", type=Path)
    print(json.dumps(compare(json.loads(ap.parse_args().path.read_bytes())), indent=2))
