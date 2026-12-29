"""Optional dedicated research and shared-queue crisis hulls.

Resources are whole units here. Combat weight is a stress proxy, not a fit to
Contingency losses. Each row gives minerals, food, alloys, days, capacity,
energy upkeep, mineral upkeep, food upkeep, twice alloy upkeep, combat weight.
"""

import torch

from .objectives63 import Bounded, Events
from .paths61 import GENESIS, NEMESIS
from .production56 import S

NAMES = (
    "ordinary",
    "crisis_corvette",
    "crisis_destroyer",
    "crisis_cruiser",
    "escort",
    "battlecruiser",
    "titan",
    "mauler",
    "weaver",
    "harbinger",
    "stinger",
    "star_eater",
)
HULLS = (
    (0, 0, 0, 0, 5, 0, 0, 0, 0, 100),
    (300, 0, 0, 30, 5, 1, 1, 0, 0, 100),
    (550, 0, 0, 60, 10, 2, 2, 0, 0, 200),
    (900, 0, 0, 120, 20, 4, 4, 0, 0, 400),
    (0, 0, 500, 200, 10, 2, 0, 0, 2, 250),
    (0, 0, 2000, 600, 20, 8, 0, 0, 8, 1000),
    (0, 0, 10000, 1800, 40, 16, 0, 0, 16, 2000),
    (0, 200, 200, 300, 5, 0, 0, 3, 1, 100),
    (0, 200, 200, 480, 10, 0, 0, 6, 2, 200),
    (0, 500, 500, 960, 15, 0, 0, 12, 4, 400),
    (0, 2500, 2500, 1920, 20, 0, 0, 24, 8, 800),
    (0, 0, 0, 6000, 0, 0, 0, 0, 0, 1000),
)
PHYSICS = (10000, 50000, 100000, 200000, 300000)


class Yard:
    def __init__(self, g):
        s = g.e.s
        z = s.ships.clone() * 0
        self.table = z.new_tensor(HULLS)
        self.price = z.new_tensor(PHYSICS) * S
        self.code = torch.arange(len(HULLS), device=z.device)
        self.route = g.paths
        self.bio = g.profiles["bio"].flatten()
        self.fields = z.new_tensor([0, 1, 2])
        self.law = z.new_tensor([62, 19])
        self.count = z.new_zeros((len(z), len(HULLS)))
        self.delivered = self.count.clone()
        self.lost = self.count.clone()
        self.queue = torch.zeros_like(s.ship_work)
        self.bill = torch.zeros_like(s.stock)
        self.paid = self.bill.clone()
        self.active = z.bool()
        for key in (
            "physics hull fp hp completed special eaters claimed crisis_losses "
            "committed spent_dark theses"
        ).split():
            setattr(self, key, z.clone())

    def adjust(self, b, s, f):
        # Only the *new* research posts use the fitted co-product extension.
        old = b.jobs[:, 5]
        extra = (s.jobs[:, 5] - old).clamp_min(0) * (old > 0)
        generated = b.cash[:, 0, 5, :2] * extra[:, None] // old.clamp_min(1)[:, None]
        reduction = generated * (100 - self.law) // 100
        f[:, 0, 5, :2] -= reduction * (S + s.productivity[:, None]) // S
        # Partial shrinkage for additional non-hive mining posts with bonus.
        base = b.jobs[:, 1]
        new = (s.jobs[:, 1] - base).clamp_min(0) * (base > 0) * b.bonus * (~b.hive)
        diff = 12082 - b.cash[:, 0, 1, 1] // base.clamp_min(1)
        f[:, 0, 1, 1] += diff * new * (S + s.productivity) // (2 * S)

    def begin(self, s, live):
        p = self.route
        self.active = live.flatten()
        self.level = p.peak.flatten()
        self.genesis = (p.route.flatten() == GENESIS) & self.active
        self.nemesis = (p.route.flatten() == NEMESIS) & self.active
        # Two granted ships are from the endgame event. Do not charge naval capacity.
        grant = (self.nemesis & (self.level == 4) & (self.claimed == 0)).long() * 2
        self.claimed += grant
        self.count[:, 11] += grant
        self.delivered[:, 11] += grant
        s.ships += grant
        s.fleet_start += grant
        self.update(s)
        self.thesis = (
            self.genesis & (self.level >= 3) & (self.physics == 4) & (self.theses < 2)
        )
        self.study = self.thesis | (
            self.genesis & (self.physics <= self.level) & (self.physics < 5)
        )
        self.previous = self.completed.clone()
        need = torch.where(self.bio, (self.hull - 1).clamp_min(0) + 1, self.hull + 1)
        self.learn = (
            self.genesis & (self.level >= need) & (self.hull < 3 + self.bio.long())
        )
        self.topic = torch.where(self.bio, 1, 2)
        self.fee = torch.where(
            self.thesis,
            (75000 + self.theses * 70000) * S,
            self.price[self.physics.clamp_max(4)],
        )
        self.kind = torch.where(self.nemesis, self.level.clamp_max(3), 0)
        self.kind = torch.where(
            self.genesis & (self.hull > 0),
            self.hull + 3 + 3 * self.bio.long(),
            self.kind,
        )

    def research(self, points, freeze):
        # Spend each credit only once. Unspent overshoot returns to ordinary research.
        paid = (
            points[:, 0].minimum((self.fee - self.fp).clamp_min(0))
            * self.study
            * ~freeze
        )
        other = (
            points.gather(1, self.topic[:, None])[:, 0].minimum(
                (70000 * S - self.hp).clamp_min(0)
            )
            * self.learn
            * ~freeze
        )
        self.fp += paid
        self.hp += other
        done = self.study & (self.fp >= self.fee)
        learned = self.learn & (self.hp >= 70000 * S)
        applied = done & self.thesis
        self.physics += done & ~self.thesis
        self.theses += applied
        # One objective award per application. Random thesis side effects are unmodelled.
        law = ((8000 - self.route.empires * 400 + 250) // 500 * 500).clamp_min(1000)
        self.route.points += applied.reshape_as(self.route.points) * law
        self.hull += learned
        self.fp -= done * self.fee
        self.hp -= learned * (70000 * S)
        self.study &= ~done
        self.learn &= ~learned
        self.completed = self.physics + self.hull + self.theses
        self.committed += paid + other
        return (
            points
            - paid[:, None] * (self.fields == 0)
            - other[:, None] * (self.fields == self.topic[:, None])
        )

    def order(self, s, stock, free, requested, reserve):
        # At most one order per month on an actual free lane. Replacements pay dark matter.
        dark = self.route.dark.flatten()
        replace = (
            self.nemesis
            & (self.level == 4)
            & (self.eaters < 2)
            & ~(self.queue == 11).any(1)
            & (dark >= 10000)
        )
        kind = torch.where(replace, 11, self.kind)
        costs = self.table[kind]
        self.duration = (costs[:, 3] + 29) // 30
        ask = costs[:, :3] * S
        can = (
            requested
            & free.any(1)
            & (kind > 0)
            & (stock[:, 1:3] >= ask[:, :2]).all(1)
            & (stock[:, 4] >= ask[:, 2] + reserve)
        )
        self.debit = stock.new_zeros(stock.shape)
        self.debit[:, 1:3] = ask[:, :2] * can[:, None]
        self.debit[:, 4] = ask[:, 2] * can
        stock -= self.debit
        self.paid += self.debit
        darkbill = 10000 * (can & replace)
        dark -= darkbill
        self.spent_dark += darkbill
        first = free & (free.long().cumsum(1) == 1) & can[:, None]
        self.queue = torch.where(first, kind[:, None], self.queue)
        return can

    def finish(self, s, done):
        delivered = (self.queue * done)[:, :, None] == self.code
        added = delivered.sum(1) * (self.code > 0)
        self.count += added
        self.delivered += added
        self.queue.masked_fill_(done, 0)
        self.update(s)

    def update(self, s):
        self.special = self.count.sum(1)
        self.eaters = self.count[:, 11]
        s.naval_gain = (s.ships - self.special) * 5 + (
            self.count * self.table[:, 4]
        ).sum(1)
        self.bill[:, :3] = (self.count[:, :, None] * self.table[:, 5:8]).sum(1) * S
        self.bill[:, 4] = (self.count * self.table[:, 8]).sum(1) * (S // 2)

    def power(self, g, power, fleet):
        bonus = (self.count * (self.table[:, 9] - 100)).sum(1)
        return power + power * g.view(bonus) // (fleet.clamp_min(1) * 100)

    def casualties(self, s, loss):
        # Deterministic loss apportionment over all new hull classes.
        size = (s.ships + loss).clamp_min(1)
        cumulative = self.count.cumsum(1)
        # Rounding from the end keeps totals valid even when the fleet is wiped.
        lost = (cumulative * loss[:, None] + size[:, None] // 2) // size[:, None]
        lost[:, 1:] = lost[:, 1:] - lost[:, :-1]
        self.count -= lost
        self.lost += lost
        self.update(s)


class Route(Events):
    def needle_ready(self):
        return (
            (self.peak >= 4)
            & (self.yard.physics.reshape_as(self.peak) >= 5)
            & (self.yard.theses.reshape_as(self.peak) >= 2)
        )

    def promote(self, active, tech):
        super().promote(active, tech)
        learned = self.yard.physics.reshape_as(self.peak)
        learned = learned.minimum(
            3 + (self.yard.theses.reshape_as(self.peak) >= 2).long()
        )
        self.peak = torch.where(
            self.route == GENESIS, self.peak.minimum(learned), self.peak
        )


class Calibrated(Bounded):
    path_class = Route

    def __init__(self, g, *args):
        super().__init__(g, *args)
        g.paths.yard = g.e.s.yard = self.yard = Yard(g)

    def prepare(self, g, live):
        super().prepare(g, live)
        self.yard.begin(g.e.s, live)

    def record(self, g, delivered, share, home):
        super().record(g, delivered, share, home)
        y = self.yard
        err = (y.delivered - y.count - y.lost).abs().amax()
        err = err.maximum((y.special - g.e.s.ships).clamp_min(0).amax()).maximum(
            (-y.count).clamp_min(0).amax()
        )
        g.error = g.error.maximum(err)
