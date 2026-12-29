import re
from collections import Counter, defaultdict

from .snapshot63 import section, snap


def blocks(b, key):
    entries = re.split(rb"\n\t(\d+)=\n\t\{", section(b, key))
    return zip(entries[1::2], entries[2::2], strict=True)


def fleet_evidence(path):
    """Read hulls in service, ignoring unused design templates and refit targets."""
    b = snap(path)
    year, month = map(int, re.search(rb'\ndate=\s*"(\d+)\.(\d+)\.', b).groups())
    members = {}
    for i, v in blocks(b, b"country"):
        entry = re.search(rb"\n\t\tcrisis_progression=\n\t\t\{(.*?)\n\t\t\}", v, re.S)
        machine = b'\n\t\ttype="ai_empire"' in v
        if not machine and not entry:
            continue
        owned = re.search(rb"\n\t\t\towned_fleets=\n\t\t\t\{(.*?)\n\t\t\t\}", v, re.S)
        fleets = (
            set(re.findall(rb"\n\t\t\t\t\tfleet=(\d+)", owned[1])) if owned else set()
        )
        tech = re.findall(rb'\n\t\t\ttechnology="tech_cosmogenesis_(\w+)"', v)
        members[int(i)] = dict(
            month=year * 12 + month,
            route="machine"
            if machine
            else re.search(rb'path="(\w+)"', entry[1])[1].decode(),
            level=0 if machine else entry[1].count(b"level="),
            technology=sorted(k.decode() for k in tech),
            owned=fleets,
        )
    if not members:
        return {}
    sizes = {}
    for k, v in blocks(b, b"ship_design"):
        names = re.findall(rb'\n\t\t\t\tship_size="(\w+)"', v)
        if names:
            sizes[k] = names
    by_fleet = defaultdict(Counter)
    for i, v in blocks(b, b"ships"):
        ref = re.search(rb"\n\t\tfleet=(\d+)", v)
        design = re.search(rb"ship_design_implementation=\n\t\t\{\s+design=(\d+)", v)
        if not ref:
            continue
        names = sizes.get(design[1], []) if design else []
        index = re.search(rb"\n\t\t\tgrowth_stage=(\d+)", v)
        idx = int(index[1]) if index else 0
        by_fleet[ref[1]][names[idx].decode() if idx < len(names) else "unknown"] += 1
    powers = {}
    for k, v in blocks(b, b"fleet"):
        m = re.search(rb"\n\t\tmilitary_power=([\d.]+)", v)
        if m:
            powers[k] = float(m[1])
    for row in members.values():
        owned = row.pop("owned")
        all_owned = Counter()
        pure = []
        for k in sorted(owned):
            all_owned.update(by_fleet[k])
            if k in powers and len(by_fleet[k]) == 1:
                name, count = next(iter(by_fleet[k].items()))
                if name.startswith(("cosmo_crisis_", "crisis_")) or name in (
                    "corvette",
                    "destroyer",
                    "cruiser",
                    "battleship",
                    "frigate",
                    "star_eater",
                ):
                    pure.append([name, count, powers[k]])
        row["pure"] = pure
        row.update(fleets=len(owned), counts=dict(all_owned))
    return members
