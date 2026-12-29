"""Tradition plans, ascension eligibility and exclusive staged construction."""

import torch

from .discovery65 import EFFECTS, effect
from .production56 import S
from .topology65 import ordered

BIO = ("genetics", "cloning", "mutation", "purity")
MACHINE = ("virtuality", "modularity", "nanotech")
FIELDS = (
    "energy",
    "minerals",
    "food",
    "consumer_goods",
    "alloys",
    "influence",
    "trade",
    "unity",
    "physics_research",
    "society_research",
    "engineering_research",
)


def schedule(bank, key):
    adopt, *middle, end = bank["branches"][key]
    deps = {n: [x for x in bank["nodes"][n]["deps"] if x in middle] for n in middle}
    middle = ordered(middle, deps, {})
    return [[adopt]] + [[k] for k in middle[:-1]] + [[middle[-1], end]]


def plan(bank, objective, style, pref, hive, machine, variant):
    if machine:
        asc = MACHINE[variant % 3]
    elif hive:
        asc = "cybernetics" if pref == 2 else BIO[variant % 4]
    else:
        asc = (
            BIO[variant % 4],
            "cybernetics",
            "synthetics",
            ("psionics", "psionics_shroud")[variant % 2],
        )[pref - 1]
    first = ("expansion", "discovery", "supremacy", "domination")[objective]
    rest = (
        "prosperity",
        "supremacy",
        "discovery",
        "domination",
        "expansion",
        "synchronicity" if hive or machine else "harmony",
        "logistics",
    )
    trees = list(
        dict.fromkeys(
            (first, ("prosperity", "supremacy", "discovery", "expansion")[style], *rest)
        )
    )[:6]
    trees.insert(3, asc)
    return trees


class Government:
    def __init__(self, bank, g, c, machine):
        self.keys = list(bank["branches"])
        tables = []
        for k in self.keys:
            rows = []
            for step in schedule(bank, k):
                rows.append(
                    [
                        sum(v)
                        for v in zip(*[effect(bank["nodes"][n]["mod"]) for n in step])
                    ]
                )
            tables.append(rows)
        job = g.z.flatten()
        variant = (g.seed[:, None] + torch.arange(g.n, device=job.device)) % 12
        args = (
            torch.stack(
                [
                    c.objective,
                    c.style,
                    c.preference,
                    c.hive.expand_as(g.z),
                    machine,
                    variant,
                ],
                2,
            )
            .reshape(-1, 6)
            .tolist()
        )
        schemes = [plan(bank, *a) for a in args]
        self.order = job.new_tensor(
            [[self.keys.index(k) for k in row] for row in schemes]
        )
        self.asc = self.order[:, 3]
        self.index = torch.arange(len(job), device=job.device)
        self.steps = job.new_tensor(tables)[self.order].flatten(1, 2).cumsum(1)
        self.effects = self.steps[:, 0] * 0
        self.machine = machine.flatten()

    def active(self, s, key):
        return (self.asc == self.keys.index(key)) & (s.picks >= 24)

    def apply(self, s):
        self.effects = (
            self.steps[self.index, (s.picks - 1).clamp(0, 41)] * (s.picks > 0)[:, None]
        )


class Works:
    def __init__(self, g, bank):
        self.names = list(bank["mega"])
        z = g.z.flatten()
        self.kind = z.clone()
        self.stage = z.clone()
        self.left = z.clone()
        self.ready = z.clone()
        self.flow = z.new_zeros((len(z), 11))
        self.mod = z.new_zeros((len(z), len(EFFECTS)))
        self.paid = torch.zeros_like(g.e.s.stock)
        self.completed = z.clone()
        self.start = z.clone()
        rows = []
        for name, item in bank["mega"].items():
            data = []
            for step in item["stages"]:
                cost = [step["cost"].get(x, 0) for x in FIELDS[:8]]
                gain = [step["flow"].get(x, 0) for x in FIELDS]
                if step["months"] <= 0 or cost[4] <= 0:
                    raise ValueError(name)
                data.append([step["months"], *cost, *gain, *effect(step["mod"])])
            rows.append(data)
        self.length = z.new_tensor(list(map(len, rows)))
        width = max(map(len, rows))
        self.rows = z.new_tensor([row + [row[-1]] * (width - len(row)) for row in rows])

    def begin(self, g, science, live, objective, bio, wonder=False):
        # One megaproject slot. No undiscovered site, no borrowed construction points.
        keys = science.key
        allowed = science.mask[:, keys[1:]] & science.mask[:, keys[0], None]
        if wonder:
            allowed[:, :2] &= science.wonders[:, None]
            allowed[:, 2:] = False
        else:
            allowed[:, :2] = False
        target = objective.new_tensor([4, 2, 3, 5])[objective]
        rank = objective.new_tensor([0, 0, 6, 4, 5, 3, 2]) + 10 * (
            target[:, None] == torch.arange(len(self.names), device=live.device)
        )
        kind = rank.masked_fill(~allowed, -1).argmax(1)
        if wonder:
            kind = torch.where(allowed[:, 1] & (objective == 2), 1, kind)
        self.kind = torch.where((self.stage == 0) & (self.left == 0), kind, self.kind)
        row = self.rows[self.kind, self.stage.clamp_max(self.rows.shape[1] - 1)]
        stock = g.e.s.stock
        cost = row[:, 1:9].clone()
        cost[:, 2] += cost[:, 4] * 7 * bio // 4
        cost[:, 4] -= cost[:, 4] * bio // 2
        cost *= S
        ok = (
            allowed.gather(1, self.kind[:, None])[:, 0]
            & live
            & (self.left == 0)
            & (self.stage < self.length[self.kind])
            & (stock >= cost).all(1)
        )
        bill = cost * ok[:, None]
        before = stock.clone()
        stock -= bill
        self.paid += bill
        self.left += row[:, 0] * ok
        self.start += (self.start == 0) * ok * (2200 + g.turn * 5)
        g.error = g.error.maximum((before - bill - stock).abs().max()).maximum(
            (-stock).clamp_min(0).max()
        )

    def settle(self, live):
        done = (self.left > 0) & (self.left <= 60) & live
        self.left = (self.left - 60 * live).clamp_min(0)
        self.stage += done
        self.completed += done & (self.stage == self.length[self.kind])
        row = self.rows[self.kind, (self.stage - 1).clamp_min(0)]
        self.flow = row[:, 9:20] * (self.stage > 0)[:, None] * S
        self.mod = row[:, 20:] * (self.stage > 0)[:, None]

    def has(self, name):
        return (self.kind == self.names.index(name)) & (self.stage > 1)

    def yards(self):
        return (
            self.has("mega_shipyard")
            * (self.stage - 1)
            .clamp_min(0)
            .new_tensor([0, 0, 5, 10, 20])[self.stage.clamp_max(4)]
        )
