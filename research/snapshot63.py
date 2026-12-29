"""Read-only extractor for trusted text saves. Keep all output private.
Uses branch-specific indentation. Refuse inconsistent histories rather than filling gaps.
"""

import re
import zipfile


def snap(z):
    with zipfile.ZipFile(z) as f:
        if f.getinfo("gamestate").file_size > 512 * 1024 * 1024:
            raise ValueError("oversize archive")
        return f.read("gamestate")


def section(b, k):
    _, found, tail = b.partition(b"\n" + k + b"=\n{")
    body, closed, _ = tail.partition(b"\n}")
    if not found or not closed:
        raise ValueError("unsupported or incomplete section")
    return body


def parse(z):
    b = snap(z)
    year, month, day = map(
        int, re.search(rb'\ndate=\s*"(\d+)\.(\d+)\.(\d+)"', b).groups()
    )

    def blocks(key):
        f = re.split(rb"\n\t(\d+)=\n\t\{", section(b, key))
        return dict(zip(map(int, f[1::2]), f[2::2]))

    def field(k, v):
        m = re.search(rb"\n\t\t" + k + rb"=\n\t\t\{(.*?)\n\t\t\}", v, re.S)
        return m[1] if m else b""

    countries = {
        k: v for k, v in blocks(b"country").items() if b'\n\t\ttype="default"' in v
    }
    if not countries:
        raise ValueError("no regular empires in snapshot")
    histories = []
    stats = {}
    pacts = set()
    truces = set()
    wars = set()
    ages = []
    pacttrust = []
    for k, v in countries.items():
        crisis = field(b"crisis_progression", v)
        if crisis:
            path = re.search(rb'path="(\w+)"', crisis)
            points = {
                a.decode().removeprefix("crisobj_"): float(value)
                for a, value in re.findall(
                    rb'objective="(\w+)"\s+progress=([0-9.]+)', crisis
                )
            }
            histories.append(
                dict(
                    country=k,
                    path=path[1].decode() if path else None,
                    level=crisis.count(b"level="),
                    obj=points,
                    tech=v.count(b'\n\t\t\ttechnology="'),
                    playable=len(countries),
                    month=year * 12 + month,
                )
            )
        perks = re.findall(rb'"(ap_\w+)"', field(b"ascension_perks", v))
        trs = re.findall(rb'"(tr_\w+)"', field(b"traditions", v))
        stats[k] = (
            len(trs),
            sum(a.endswith(b"_finish") for a in trs),
            len(perks),
            [a.decode() for a in perks],
            sum(a.endswith(b"_adopt") for a in trs),
        )
        for rel in re.findall(rb"\n\t\t\trelation=\n\t\t\t\{(.*?)\n\t\t\t\}", v, re.S):
            ix = re.search(rb"\n\t\t\t\tcountry=(\d+)", rel)
            if not ix or int(ix[1]) not in countries:
                continue
            j = int(ix[1])
            pair = tuple(sorted((k, j)))
            if re.search(rb"\n\t\t\t\tdefensive_pact=(?:[1-9]|yes)", rel):
                pacts.add(pair)
                m = re.search(rb"\n\t\t\t\ttrust=([0-9.-]+)", rel)
                if m:
                    pacttrust.append(float(m[1]))
            if re.search(rb"\n\t\t\t\ttruce=\d+", rel):
                truces.add(pair)
    for v in blocks(b"war").values():

        def members(t):
            return (
                set(map(int, re.findall(rb"\n\t\t\t\tcountry=(\d+)", field(t, v))))
                & countries.keys()
            )

        edges = {
            tuple(sorted((i, j)))
            for i in members(b"attackers")
            for j in members(b"defenders")
        }
        wars.update(edges)
        start = re.search(rb'start_date=\s*"(\d+)\.(\d+)\.', v)
        if edges and start:
            ages.append((year - int(start[1])) * 12 + month - int(start[2]))
    return dict(
        t=year * 12 + month,
        stats=stats,
        pacts=sorted(pacts),
        truces=sorted(truces),
        wars=sorted(wars),
        age=ages,
        pacttrust=pacttrust,
        progression=histories,
        crisis=b'\n\t\ttype="ai_empire"' in section(b, b"country"),
    )


def ordinary_research(playable):
    return max(10, 100 - 10 * playable)


def enemy_hull(systems):
    if type(systems) is not int or systems <= 0:
        raise ValueError("positive system count required")
    return max(3, (3000 + systems // 2) // systems)


def replay(scans):
    """Compare adjacent observations inside one research history."""
    if not scans or any(
        x["path"] != "cosmogenesis_path"
        or x["run"] != scans[0]["run"]
        or x["country"] != scans[0]["country"]
        for x in scans
    ):
        raise ValueError("one observed cosmogenesis history required")
    rows = []
    for x, y in zip(scans, scans[1:]):
        if y["month"] <= x["month"]:
            raise ValueError("non-increasing observation date")
        if ordinary_research(x["playable"]) != ordinary_research(y["playable"]):
            raise ValueError("unknown event-date conversion")
        delta = y["tech"] - x["tech"]
        actual = y["obj"]["research_tech"] - x["obj"]["research_tech"]
        if delta < 0 or actual < 0:
            raise ValueError("history reset")
        rows.append(
            dict(
                tech=delta,
                actual=actual,
                legacy=800 * delta,
                predicted=ordinary_research(x["playable"]) * delta,
            )
        )
    return rows
