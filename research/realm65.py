"""Integrate branches, technology, projects, maintenance and external wars in an opt-in league."""

import torch

from .arsenal64 import Calibrated, Route
from .burden64 import Navy
from .discovery65 import Science
from .fronts65 import Fronts
from .planning56 import init
from .production56 import S, inputs
from .society65 import Government, Works


class Finale(Route):
    def grow(self, pain):
        scale = (1100 - self.size).clamp(100, 1000)
        self.hearts += (
            pain * 60 * self.growth * scale * (1 + 2 * self.digest.long()) // 1000
        )
        return self.hearts >= 1200000


class FleetBudget(Navy):
    def request(self, b, s, default):
        target = (s.elapsed + 12) * s.urgency // 480
        room = (
            b.naval + s.naval_gain + (s.ship_work == 1).sum(1) * 5
        ) < self.cap * self.order // 100
        return (s.fleet_start < target) & room


def virtual_bonus(worlds):
    return (750 - 100 * worlds).clamp_min(-900)


class Realm(Calibrated):
    path_class = Finale
    survival = False
    multiple = True
    sleepers = False
    local_response = False
    no_research = False
    growth_actions = True
    rotation = 0
    machine_seats = ()

    def __init__(self, g, *args):
        data = self.bank
        seats = self.openings
        if len(seats) != g.n or len(self.initial) != g.n:
            raise ValueError("one profile and tech list per seat")
        original = g.z.new_tensor([x["bonus"] for x in seats])
        seat = torch.arange(g.n, device=g.z.device)
        rotation = self.rotation
        if rotation == "paired":
            rotation = (torch.arange(len(g.seed), device=g.z.device) % 2)[:, None]
        # Brackets rotate policies by one seat per seed. Invert the treatment
        # after a full rotation so each policy faces both settings in each seat.
        treatment = allocation(g.seed, seat, rotation)
        if self.rotation == -1:
            treatment = original.bool().expand_as(g.z)
        self.original = original.expand_as(g.z).flatten()
        self.treatment = treatment
        machine = torch.zeros_like(treatment)
        for slot in self.machine_seats:
            machine[:, slot] = True
        groups = [
            dict(x, bonus=int(flag))
            for flags in treatment.tolist()
            for flag, x in zip(flags, seats)
        ]
        b = g.e.b = inputs(groups, g.z.device)
        s, g.e.f = init(b, ["full"] * len(groups))
        g.e.s = s
        # Keep construction lanes independent of the surface queues.
        s.ship_clock = s.ships.new_zeros((len(groups), 32))
        s.ship_work = s.ship_clock.clone()
        s.yard_lanes = torch.arange(32, device=g.z.device)[None, :]
        g.e.f.market.fill_(True)
        super().__init__(g, *args)
        self.fronts = Fronts(g, self, self.multiple)
        self.gov = Government(data, g, self, machine)
        self.works = Works(g, data)
        self.wonder = Works(g, data)
        self.science = Science(data, g, self.initial)
        self.fx = self.gov.effects.clone()
        self.origins = b.shipyards.clone()
        self.limit = b.limit.clone()
        self.navy = s.navy = FleetBudget(
            50 * (1 + b.bonus), b.bonus * 0 + 100, b.bonus * 0 + 100
        )
        self.totals = s.stock * 0
        self.funded = g.z.clone()
        self.donated = g.z.clone()
        self.prev_size = g.z.clone()
        self.waived = g.z.clone()
        self.direct = g.z.clone()
        self.ascend = g.z.flatten().bool()
        self.live = self.ascend.clone()
        self.yard.law = self.yard.law.clone()
        self.standing = s.ships.clone()
        self.stability = (b.bonus - self.original) * 20
        self.scaling = (1000 + b.bonus * 1000) // (1 + self.original)
        self.invested = s.ships.clone()
        self.transferred = s.ships.clone()
        self.lathe = s.ships.clone()
        self.logic = s.ships.clone()
        self.clock = s.ships.clone()
        self.war_turns = g.z.clone()
        self.research_ticks = s.ships.clone()
        self.shipyard_gain = s.ships.clone()
        g.paths.digest = g.z.bool()
        s.realm = self

    def arrive(self, g, active):
        self.fronts.arrive(g, active)

    def duration(self, duration, column):
        speed = (1000 + self.fx[:, column]).clamp_min(100)
        return ((duration * 1000 + speed - 1) // speed).clamp_min(1)

    def reinforce(self, s, stock, free, fleet, rate, reserve, duration):
        # Additional completed shipyard lanes can place conventional orders in parallel.
        room = (
            (self.navy.cap * self.navy.order // 100 - self.standing - s.naval_gain) // 5
            - (s.ship_work == 1).sum(1)
        ).clamp_min(0)
        demand = ((s.elapsed + 12) * s.urgency // 480 - s.fleet_start).clamp_min(0)
        cash = (stock[:, 4] - reserve).clamp_min(0) // rate.clamp_min(1)
        units = room.minimum(demand).minimum(cash).minimum(self.yards) * fleet
        left = free & (s.ship_work == 0)
        add = left & (left.long().cumsum(1) <= units[:, None])
        total = add.sum(1)
        s.ship_clock += add * duration[:, None]
        s.ship_work += add
        s.fleet_start += total
        self.shipyard_gain += total
        stock[:, 4] -= total * rate
        return total * rate

    def prepare(self, g, live):
        super().prepare(g, live)
        s, b = g.e.s, g.e.b
        self.live = live.flatten()
        self.ascend = (self.path > 0).flatten()
        self.gov.apply(s)
        self.fx = (
            self.gov.effects + self.works.mod + self.wonder.mod + self.science.effects
        )
        if self.no_research:
            self.yard.study.zero_()
            self.yard.learn.zero_()
        x = self.fx
        self.yards = self.works.yards()
        b.shipyards = self.origins + self.yards
        extra = x[:, 23].clamp_min(0)
        b.limit = (
            self.limit
            + extra[:, None] * self.limit.new_tensor([1, 1, 1, 1, 1, 0, 1, 0]) * S
        )
        self.navy.cap = (
            (50 + x[:, 6] + 25 * s.bases) * (1000 + 1000 * b.bonus + x[:, 7]) // 1000
        ).clamp(1, 9999)
        self.navy.order = (
            100
            + 30
            * ((self.objective == 2) | g.war.any(2) | (g.hazard > 0)[:, None]).flatten()
        )
        self.standing = b.naval.clone()
        self.works.begin(
            g, self.science, self.live, self.objective.flatten(), self.yard.bio
        )
        # Proxy a free perk after five completed trees. Options still require paid research.
        self.science.wonders |= (
            self.works.completed.bool() & (s.picks >= 30) & self.live
        )
        self.wonder.begin(
            g,
            self.science,
            self.live,
            self.objective.flatten(),
            self.yard.bio,
            wonder=True,
        )
        self.war_turns += g.war.any(2) & live
        self.pay_projects(g, live)
        self.resource = (x[:, 11] + 6 * (x[:, 14] + self.stability)).clamp_min(-500)
        self.resource += self.gov.active(s, "synthetics") * x[:, 26]
        self.resource += self.gov.active(s, "virtuality") * virtual_bonus(s.worlds)
        self.wages = (
            (
                1000
                + self.resource[:, None]
                + torch.stack(
                    [
                        x[:, 12] + x[:, 16],
                        x[:, 12] + x[:, 15],
                        x[:, 12] + x[:, 17],
                        x[:, 11] * 0,
                        x[:, 18],
                        x[:, 11] * 0,
                        x[:, 30],
                        x[:, 11] * 0,
                    ],
                    1,
                )
            ).clamp_min(100)
            * self.scaling[:, None]
            // 1000
        )
        self.maintenance = (
            1000 + x[:, 13, None] + x[:, 21, None] * (s.roles == 5)
        ).clamp_min(100)
        self.upkeep = (1000 + x[:, 8]).clamp_min(100)
        self.staff_cost = (
            1000
            + x[:, 29]
            + x[:, 27] * self.gov.active(s, "synthetics")
            + x[:, 28] * self.gov.active(s, "cybernetics")
        ).clamp_min(0)

    def size(self, b, s):
        x = self.fx
        pop = s.population * (1000 + x[:, 2]).clamp_min(0) // 200 - b.population * 5
        cols = (s.worlds * (1000 + x[:, 3]).clamp_min(0) - b.worlds * 1000) * 20
        sites = s.finished * (1000 + x[:, 4]).clamp_min(0) // 2
        systems = s.outposts * (1000 + x[:, 5]).clamp_min(0)
        raw = (b.initial[:, 2] * 1000 + pop + cols + sites + systems).clamp_min(0)
        return raw * (1000 + x[:, 1]).clamp_min(0) // 1000000

    def income(self, b, s, flow):
        flow[:, 0, :8] = flow[:, 0, :8] * self.wages[:, :, None] // 1000
        flow[:, 1, :8] = flow[:, 1, :8] * self.maintenance[:, :, None] // 1000
        flow[:, 1, 10] = flow[:, 1, 10] * self.staff_cost[:, None] // 1000
        flow[:, 0, 12, :8] = flow[:, 0, 12, :8] * (1000 + self.fx[:, 19, None]) // 1000
        flow[:, 0, 12, 8:] = flow[:, 0, 12, 8:] * (1000 + self.fx[:, 20, None]) // 1000
        flow[:, 0, 12] += self.works.flow.clamp_min(0)
        flow[:, 1, 12] += (-self.works.flow).clamp_min(0)
        flow[:, 0, 12] += self.wonder.flow.clamp_min(0)
        flow[:, 1, 12] += (-self.wonder.flow).clamp_min(0)

    def charge(self, b, s, f):
        f[:, 1, 11, :8] = f[:, 1, 11, :8] * self.upkeep[:, None] // 1000

    def resolve(self, g, field, live):
        self.science.tick(
            g,
            field.flatten(),
            self.fx[:, 22],
            live.flatten(),
            g.e.f.technology | self.no_research,
        )
        self.works.settle(live.flatten())
        self.wonder.settle(live.flatten())

    def power(self, g):
        # Equipment tiers affect combat. Generic non-military completions add no firepower.
        ordinary = 100 + self.science.power * 12
        power = g.view(
            ordinary * (1000 + self.fx[:, 10] + self.fx[:, 32]).clamp_min(100) // 1000
        )
        return power * (1000 - 250 * g.paths.digest.long()) // 1000

    def pay_projects(self, g, live):
        s = g.e.s
        p = g.paths
        bio = self.yard.bio
        # One-time digestion approach price from the finale situation.
        food = g.view(s.stock[:, 2])
        paid = (
            live
            & (p.route == 3)
            & (p.stage == 3)
            & ~p.digest
            & (food >= 2500 * S)
            & self.growth_actions
        )
        food -= paid * 2500 * S
        p.digest |= paid
        self.funded += paid * 2500
        # Pay for a Lathe and for its operation. A workforce transfer removes existing workers.
        available = (
            live.flatten()
            & self.yard.genesis
            & (self.yard.physics >= 1)
            & ~self.gov.active(s, "virtuality")
        )
        charge = s.stock * 0
        charge[:, 5] = 300 * S
        charge[:, 4] = (15000 - 7500 * bio) * S
        charge[:, 2] = 26250 * bio * S
        start = (
            available
            & (self.clock == 0)
            & (self.lathe == 0)
            & (s.stock >= charge).all(1)
        )
        s.stock -= charge * start[:, None]
        self.clock += start * 80
        ready = (self.clock > 0) & (self.clock <= 60) & available
        old = self.lathe > 0
        self.clock = (self.clock - 60 * available).clamp_min(0)
        self.lathe += ready
        idle = s.jobs[:, 8].clamp_min(0)
        # No imaginary population, no production in the build period.
        transfer = (
            idle.minimum((5000 - self.transferred).clamp_min(0)) * old * available
        )
        s.jobs[:, 8] -= transfer
        s.population -= transfer
        self.transferred += transfer
        pop = self.transferred
        energy = (
            pop.square() * 45 * 60 // 4
        )  # 4.5 per 100 times population/4000 in 1e-5 units
        work = available & old & (s.stock[:, 0] >= energy)
        s.stock[:, 0] -= energy * work
        self.logic += pop.square() * 60 * work // 8000000
        p.points += g.view(pop.square() * 60 * work // 8000000)
        s.research += ((pop.square() * 60 * 375 // 2000) * work)[:, None]
        self.invested += energy * work

    def objectives(self, g, live, change, killed):
        p = g.paths
        # Only an actual starbase loss can credit occupation. System transfers alone are not proof.
        eligible = live & (p.route == 3) & (p.stage >= 2) & self.growth_actions
        x = p.growth.double() / 1000
        factor = 24 * x / (x.sqrt() * (0.5 + x)).clamp_min(0.01)
        # Conservative proxy: only direct combat kills, small-ship size coefficient.
        feed = (p.eligible_kills * factor * 0.5 / 10 * 5).long() * eligible
        p.growth = (p.growth + feed).clamp_max(6550)
        nexus = g.view(self.works.completed.bool() & self.works.has("think_tank"))
        credit = ((600 - 50 * p.empires + 100) // 200 * 200).clamp_min(200) * 5
        p.points += credit * nexus * live * (p.route == 2)


def allocation(seeds, seat, rotation=0):
    return (seat[None, :] + seeds[:, None] // 16) % 2 == rotation


def campaign(bank, seats, initial, **options):
    return type(
        "ConfiguredRealm",
        (Realm,),
        dict(bank=bank, openings=seats, initial=initial, **options),
    )
