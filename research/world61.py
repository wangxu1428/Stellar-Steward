"""A five-year strategic step wraps sixty audited monthly settlements per seat.

This is a competitive research abstraction. No client, full map or game assets.
Rows are independent universes. Each column is one policy-controlled empire.
"""

import torch

from .battle61 import fight
from .deck61 import draw
from .env60 import Economy
from .exchange61 import clear
from .industrial56 import S, month
from .intent60 import apply
from .invasion61 import invade
from .pact61 import treaties
from .paths61 import BEAST, GENESIS, NEMESIS, Paths, eligibility
from .victory61 import visible

ENDS = (
    "running",
    "score",
    "last_survivor",
    "extinction",
    "unresolved",
    "special",
    "tie",
)
FIELDS = (
    "industry",
    "ambition",
    "field",
    "target",
    "offer",
    "commit",
    "invest",
    "hunt",
)


def finish(land, score, special, deadline, crisis):
    """First terminal event. Equal simultaneous winners remain co-winners."""
    alive = land > 0
    count = alive.sum(1)
    special = special & alive
    clear_sky = crisis == 0
    solo = (count == 1) & clear_sky
    end_score = deadline & clear_sky & (count > 1)
    best = score.masked_fill(~alive, torch.iinfo(score.dtype).min).amax(1)
    won = alive & (solo[:, None] | ((score == best[:, None]) & end_score[:, None]))
    won = torch.where(special.any(1)[:, None], special, won)
    code = torch.zeros_like(count)
    code[end_score] = 1
    code[solo] = 2
    code[deadline & ~clear_sky] = 4
    code[special.any(1)] = 5
    code[won.sum(1) > 1] = 6
    code[count == 0] = 3
    return code, won


class Galaxy:
    def __init__(
        self,
        seats,
        seeds,
        *,
        device="cpu",
        turns=60,
        arrival=40,
        scale=1,
        profiles=None,
        goals=None,
        rosters=None,
    ):
        """Each seat needs an explicit eligibility profile to enter a special route."""
        if (
            len(seats) < 3
            or not seeds
            or not 1 <= turns <= 60
            or not 0 <= arrival <= 60
        ):
            raise ValueError("invalid scenario")
        self.n, self.batch = len(seats), len(seeds)
        self.turn, self.turns, self.arrival = 0, turns, arrival
        if rosters is not None and (
            len(rosters) != self.batch or any(len(x) != self.n for x in rosters)
        ):
            raise ValueError("one roster per galaxy")
        initial = (
            seats * self.batch
            if rosters is None
            else [seat for group in rosters for seat in group]
        )
        self.e = Economy(initial, goals, months=240, interval=12, device=device)
        self.e.months = turns * 60
        self.e.f.market.fill_(True)  # replace unilateral trades with a shared auction
        z = self.e.s.ships.reshape(self.batch, self.n).clone()
        self.z = z
        self.land = z + 4
        self.neutral = z + 12
        self.starting = self.view(self.e.b.military).clone()
        self.alive = self.land > 0
        self.hazard = z[:, 0].clone()
        self.scale = torch.as_tensor(scale, device=device, dtype=torch.long).expand(
            self.batch
        )
        if not torch.all((self.scale >= 0) & (self.scale <= 100)):
            raise ValueError("invalid stress multiplier")
        self.seed = z.new_tensor(seeds)
        self.paths = Paths(z)
        self.pact = z.new_zeros((*z.shape, self.n), dtype=torch.bool)
        self.trust = self.pact.long()
        self.known = z.new_zeros((*z.shape, 12), dtype=torch.bool)
        self.weights = z.new_tensor([10, 8, 9, 7] * 3)
        self.price = self.hazard.clone() + 4
        self.food_price = self.hazard.clone() + 2
        self.food_volume = self.hazard.clone()
        self.result = self.hazard.clone()
        self.winners = z.bool()
        self.score = z.clone()
        self.war = self.pact.clone()
        self.ended = self.hazard.clone()
        self.stats = {
            k: z.clone()
            for k in (
                "loss",
                "captured",
                "attacks",
                "aid",
                "cards",
                "allies",
                "short",
                "stars",
                "boss_losses",
                "boss_attempts",
            )
        }
        self.volume = self.hazard.clone()
        self.tax = self.hazard.clone()
        self.routes = z.clone()
        self.error = z.new_zeros(())
        self.profiles = {}
        for k, default in dict(
            independent=True,
            office=False,
            excluded=False,
            peaceful=False,
            bio=False,
            wild=False,
            restricted=False,
            black_hole=True,
        ).items():
            val = (profiles or {}).get(k, default)
            self.profiles[k] = torch.as_tensor(
                val, device=device, dtype=torch.bool
            ).expand_as(z)
        self.dlc = torch.as_tensor(
            (profiles or {}).get("enabled", False), device=device, dtype=torch.bool
        ).expand(*z.shape, 3)
        self.danger = self.alive & False
        self.campaign = None

    def view(self, x):
        return x.reshape(self.batch, self.n, *x.shape[1:])

    def legal(self):
        p = self.profiles
        reserved = getattr(self.campaign, "reserved_slot", 0)
        return eligibility(
            self.view(self.e.s.picks) // 6 - reserved,
            p["independent"],
            p["office"],
            p["excluded"],
            p["peaceful"],
            p["bio"],
            p["wild"],
            p["restricted"],
            self.dlc,
        )

    def noise(self, tag, width):
        # Counter keyed by scenario, date and seat. Other branches consume no draws.
        seq = torch.arange(self.n * width, device=self.z.device).reshape(
            1, self.n, width
        )
        k = self.seed[:, None, None] * 1009 + seq + 104729 * self.turn + 7919 * tag
        k = ((k ^ (k >> 16)) * 0x45D9F3B) & 0xFFFFFFFF
        k = ((k ^ (k >> 16)) * 0x45D9F3B) & 0xFFFFFFFF
        return (k ^ (k >> 16)) % 1000000 + 1

    def observe(self):
        """Current public state. Full information benchmark. No future rolls."""
        return {
            k: v.clone()
            for k, v in dict(
                alive=self.alive,
                land=self.land,
                fleet=self.starting + self.view(self.e.s.ships),
                route=self.paths.route,
                level=self.paths.peak + (self.paths.route > 0).long(),
                stage=self.paths.stage,
                known=self.known,
                pact=self.pact,
                trust=self.trust,
                threat=self.danger,
                war=self.war,
                crisis=self.hazard,
                legal=self.legal(),
                price=self.price,
                food_price=self.food_price,
                stock=self.view(self.e.s.stock),
                ended=self.result,
                economy=self.view(self.e.observation()),
            ).items()
        }

    def losses(self, loss):
        old = loss.minimum(self.starting)
        self.starting -= old
        new = (loss - old).flatten()
        s = self.e.s
        # Remove destroyed hulls from outstanding orders as well as upkeep and capacity.
        s.ships -= new
        s.fleet_start -= new
        s.naval_gain = s.ships * 5
        if hasattr(s, "yard"):
            s.yard.casualties(s, new)
        self.e.b.naval = self.starting.flatten() * 5
        self.e.b.military = self.starting.flatten().clone()
        self.stats["loss"] += loss

    def auction(self, alive, demand, resource=4):
        stock = self.view(self.e.s.stock)
        cap = self.view(self.e.b.limit)
        cash, goods = stock[..., 0] // S, stock[..., resource] // S
        price_now = self.price if resource == 4 else self.food_price
        wanted = torch.where(demand, 6000 if resource == 4 else 19000, 1000)
        buy = (wanted - goods).clamp_min(0) * alive
        sell = (goods - wanted).clamp_min(0) * alive
        room = (cap - stock) // S
        ca, go, price, volume, fees = clear(
            cash,
            goods,
            buy,
            sell,
            cash + room[..., 0],
            goods + room[..., resource],
            price_now,
            10,
        )
        err = ((ca - cash).sum(1) + fees).abs() + (go - goods).sum(1).abs()
        self.error = self.error.maximum(err.max())
        self.volume += volume
        self.tax += fees
        price_now.copy_(torch.where(self.result == 0, price, price_now))
        if resource == 2:
            self.food_volume += volume
        stock[..., 0] += (ca - cash) * S
        stock[..., resource] += (go - goods) * S

    @torch.inference_mode()
    def step(self, orders):
        if self.turn >= self.turns or set(orders) != set(FIELDS):
            raise ValueError("invalid turn or orders")
        values = [orders[k] for k in FIELDS]
        if any(
            x.shape != self.z.shape
            or x.device != self.z.device
            or x.dtype != torch.long
            for x in values
        ):
            raise ValueError("need one int64 order per empire per field")
        lo = self.z.new_tensor([0, 0, 0, -1, 0, 0, 0, 0])
        hi = self.z.new_tensor([8, 3, 3, self.n - 1, 1, 100, 1, 1])
        check = torch.stack(values, -1)
        if ((check < lo) | (check > hi)).any():
            raise ValueError("out of bounds")
        industry, ambition, field, target, offer, commit, invest, hunt = values
        active = self.result == 0
        live = self.alive & active[:, None]
        path = self.paths
        path.enter(ambition, self.legal(), live)
        self.routes = path.route.clone()
        b, s, f = self.e.b, self.e.s, self.e.f
        apply(b, s, f, torch.where(industry < 7, industry, 0).flatten())
        # Two additional, explicitly chosen civilian goals transfer target shares only.
        for mode, job in ((7, 2), (8, 6)):
            selected = (industry.flatten() == mode) & s.enabled[:, job].bool()
            cuts = s.shares // 4 * selected[:, None]
            s.shares -= cuts
            s.shares[:, job] += cuts.sum(1)
        if self.campaign is not None:
            self.campaign.prepare(self, live)
        f.frontier |= (self.neutral == 0).flatten()
        before = s.techs.clone()
        event_rules = getattr(self.campaign, "events", None)
        if event_rules is not None:
            hulls = s.ships.clone()
        start_outposts = s.outposts.clone()
        # Existing monthly kernel retains all its original ledger checks.
        short = torch.zeros_like(before)
        surplus = torch.zeros_like(before)
        weights = self.z.new_tensor([1, 1, 1, 2, 4])
        for _ in range(60):
            f.frontier |= s.outposts - start_outposts >= self.neutral.flatten()
            _, err = month(b, s, f, strict=True)
            self.error = self.error.maximum(err.max())
            short += (s.consecutive > 0).any(1).long()
            surplus += (s.net[:, :5].clamp_min(0) * weights).sum(1)
        self.stats["short"] += self.view(short) * live
        gained = self.view(s.outposts - start_outposts).minimum(self.neutral) * live
        self.neutral -= gained
        self.land += gained
        realm=getattr(s,"realm",None)
        if realm is not None:
            realm.resolve(self,field,live)
        tech = self.view(s.techs - before)
        _, card = draw(self.known, field, self.weights, self.noise(1, 12))
        ordinary = tech
        if hasattr(s, "yard"):
            ordinary = tech - self.view(s.yard.completed - s.yard.previous)
        acquired = (card >= 0) & (ordinary > 0) & live
        if realm is not None:
            acquired.zero_()
        self.known |= (
            torch.arange(12, device=card.device) == card[..., None]
        ) & acquired[..., None]
        self.stats["cards"] += acquired
        econ, science, arms, diplomacy = [
            self.known[..., i::4].sum(2) for i in range(4)
        ]
        # Doctrine bonuses only affect future periods.
        s.research += (science * live * 80 * S).reshape(-1, 1)
        self.auction(
            live, ((path.route == BEAST) & (path.stage <= 2)) | (industry == 7), 2
        )
        self.auction(live, (industry == 4) | (path.route == GENESIS))
        power = 100 + arms * 30 + self.view(s.techs).clamp_max(110)
        if realm is not None:
            power=realm.power(self)
        fleet = self.starting + self.view(s.ships)
        if hasattr(s, "yard"):
            power = s.yard.power(self, power, fleet)
        if event_rules is not None:
            delivered = self.view(s.ships - hulls)
        if self.turn == self.arrival:
            self.hazard = self.scale * 25000 * active
        if realm is not None:
            realm.fronts.observe(self, fleet, power, live)
        if self.campaign is not None:
            self.campaign.arrive(self, active)
        hazard = self.hazard > 0
        aim = self.noise(2, 1)[:, 0, 0] % self.n
        world = self.land * live
        if realm is not None:
            lost,destroyed,contributed=realm.fronts.battle(self,fleet,power,world,commit)
        else:
            self.hazard, lost, destroyed, contributed = invade(
                self.hazard, fleet, power, world, commit, aim, 2500 * self.scale
            )
            if self.campaign is not None:
                self.campaign.respond(self, hazard)
        if hasattr(s, "yard"):
            s.yard.crisis_losses += lost.flatten()
        self.losses(lost)
        self.stats["aid"] += contributed
        self.land -= destroyed
        live &= self.land > 0
        pair = live[:, :, None] & live[:, None, :]
        want = (torch.arange(self.n, device=target.device) == target[..., None]) & pair
        offers = offer.bool()[..., None] & ~self.danger[:, None, :]
        if event_rules is None:
            trust, pact, can = treaties(
                live, offers, want, self.trust, self.pact, hazard
            )
        else:
            trust, pact, can, want = event_rules.relations(
                self, live, offers, want, hazard
            )
        self.trust = torch.where(active[:, None, None], trust, self.trust)
        self.pact = torch.where(active[:, None, None], pact, self.pact)
        attack = want & can
        self.war = attack | attack.transpose(1, 2)
        self.stats["allies"] += pact.sum(2)
        # A task force sent to the crisis cannot fight a second battle this interval.
        deployed = (fleet * commit // 100) * hazard[:, None] * active[:,None]
        home = (fleet - deployed) * live
        if hasattr(realm,"pursuit"):
            pressure = realm.pursuit.strike(self,home,power,live)
            self.losses(pressure)
            home = home - pressure
        boss = (
            (path.route == BEAST)
            & (path.stage == 4)
            & hunt.bool()
            & invest.bool()
            & live
        )
        detached = torch.minimum(home, (3500 + power - 1) // power) * boss
        home = home - detached
        boss_loss = (detached + 2) // 3
        self.losses(boss_loss)
        self.stats["boss_losses"] += boss_loss
        self.stats["boss_attempts"] += boss & (detached > 0)
        losses, change = fight(home, power, self.land * live, attack, pact)
        self.error = self.error.maximum(change.sum(1).abs().max())
        self.losses(losses)
        self.land += change
        live &= self.land > 0
        # Split actual enemy losses among their direct opponents (round down).
        share = losses // self.war.sum(1).clamp_min(1)
        killed = (self.war * share[:, None, :]).sum(2)
        if event_rules is not None:
            event_rules.record(self, delivered, share, home)
        seized = change.clamp_min(0)
        self.stats["attacks"] += attack.any(2)
        self.stats["captured"] += seized
        if realm is not None:
            realm.objectives(self,live,change,killed)
        available = (home - losses).clamp_min(0)
        # Devour at most two owned systems per turn. No free dark matter.
        eat = (path.route == NEMESIS) & (path.peak == 4) & invest.bool() & live
        breach = (change < 0) | (destroyed > 0)
        consumed = (self.land - 1).clamp(0, 2) * eat * ~breach * (available >= 2)
        if hasattr(s, "yard"):
            consumed = consumed.minimum(self.view(s.yard.eaters))
        self.land -= consumed
        self.stats["stars"] += consumed
        stock = self.view(s.stock)
        before_stock = stock.clone()
        food, metal, special = path.advance(
            alive=live,
            fund=invest.bool(),
            bio=self.profiles["bio"],
            food=stock[..., 2] // S,
            metal=stock[..., 4] // S,
            tech=tech,
            science=science,
            kills=killed,
            captured=seized,
            consumed=consumed,
            worlds=self.view(s.worlds),
            might=detached * power,
            breach=breach,
            black_hole=self.profiles["black_hole"],
            hunt=hunt.bool()
            & (
                (detached > 0)
                | ((available > 0) & ~self.war.any(2))
                | (path.stage == 5)
            ),
        )
        stock[..., 2] -= food * S
        stock[..., 4] -= metal * S
        self.error = self.error.maximum(
            (before_stock - stock).sum(2).sub((food + metal) * S).abs().max()
        )
        self.error = self.error.maximum((-stock).clamp_min(0).max())
        self.danger = live & (
            ((path.route == NEMESIS) & (path.peak >= 4))
            | ((path.route == BEAST) & (path.stage >= 3))
        )
        if hasattr(realm,"pursuit"):
            special=realm.pursuit.resolve(self,live,special)
            self.danger |= realm.pursuit.alarm(self,live)
        self.alive = torch.where(active[:, None], self.land > 0, self.alive)
        # A separate conventional scoreboard, never a proxy for a completed special ending.
        # Observed coefficients, proxy inputs. Capable reserves provide no direct score.
        # Tech proxy sums base costs by field; economic power uses realized positive flows.
        levels = s.tech_level
        tech_power = (
            self.view((2200 * levels + 275 * levels * (levels - 1)).sum(1)) // 100
        )
        if realm is not None:
            tech_power=self.view(realm.science.value)//100
        economy = self.view(surplus) * (100 + econ * 5) // (60 * S * 100)
        base = visible(economy.double(), tech_power, self.land, self.view(s.worlds))
        base = base + self.view(s.population).double() * 0.02
        bloc = pact & (self.trust >= 90) & live[:, None, :] & (diplomacy > 0)[..., None]
        bloc &= bloc.transpose(1, 2).clone()
        score = (
            base
            + (bloc * base[:, None, :]).sum(2) * 0.1
            + self.stats["aid"] // 100 * 10
        ).long()
        self.score = torch.where(active[:, None], score, self.score)
        self.turn += 1
        code, won = finish(
            self.land, score, special, self.turn == self.turns and not getattr(realm,"survival",False), self.hazard
        )
        if realm is not None and self.turn==self.turns:
            code=torch.where(code==0,4,code)
        self.winners |= won & active[:, None]
        self.ended += self.turn * active * (code > 0)
        self.result = torch.where(active, code, self.result)
        reward = (won.double() - (~won).double()) * (active & (code > 0) & (code != 4))[
            :, None
        ]
        if self.error.item():
            raise ArithmeticError("ledger or battle invariant failed")
        return reward, self.result.clone()
