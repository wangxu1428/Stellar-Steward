"""Dormant external powers. Prices from local 4.6.2. Travel, contacts and attrition are proxies."""

import torch

from .production56 import S


def tier(income):
    # Use the higher band at the overlapping 50 boundary.
    return (income >= 50 * S).long() + sum(
        (income > v * S).long() for v in (100, 150, 200, 250)
    )


def pick_payment(stock, net, demand, price, defended, policy):
    """0 assesses a raid, 1 pays when possible, 2 refuses. No borrowing."""
    affordable = stock >= price[:, :, None]
    spare = stock + 12 * net.clamp_max(0)
    slot = spare.masked_fill(~affordable, -(2**60)).argmax(2)
    willing = (policy == 1) | ((policy == 0) & ~defended)
    accepted = demand & affordable.any(2) & willing
    fee = torch.zeros_like(stock).scatter_(
        2, slot[:, :, None], (price * accepted)[:, :, None]
    )
    return fee, demand & ~accepted


class Neighbors:
    def __init__(self, g, policy):
        self.policy = g.z.clone()
        self.policy[:, 0] = policy
        self.idx = torch.arange(g.n, device=g.z.device)
        self.charges = g.z.new_tensor([250, 500, 1000, 1500, 2000, 2500]) * S
        self.loot = (
            g.z.new_tensor(
                [
                    [200, 200, 50],
                    [300, 300, 100],
                    [500, 500, 150],
                    [700, 700, 200],
                    [900, 900, 250],
                    [1100, 1100, 300],
                ]
            )
            * S
        )
        self.cool = g.hazard.clone()
        self.contact = g.noise(610, 1)[:, :, 0] % 16 + 10
        # Two exposed approaches. Each galaxy has one fallen empire.
        self.near = g.noise(611, 1)[:, :, 0].argsort(1).argsort(1) < 2
        self.holy = (g.seed % 2 == 1)[:, None]
        self.disputed = 8 + g.noise(612, 1)[:, :, 0] % 5
        for key in (
            "tribute",
            "paid",
            "bill",
            "raids",
            "repelled",
            "looted",
            "lost",
            "demands",
            "submit",
            "cede",
            "punish",
            "feloss",
            "shame",
            "rest",
            "offend",
            "last",
            "ban",
        ):
            setattr(self, key, g.z.clone())

    def levy(self, g, live, power):
        if g.turn < 5:
            return
        s = g.e.s
        band = tier(g.view(s.net[:, 1]))
        cost = self.charges[band]
        stock = g.view(s.stock)[:, :, :3]
        net = g.view(s.net)[:, :, :3]
        # Five annual rolls, one available marauder, shared raid/cooldown clock.
        rolls = g.noise(613, 5)
        pick = g.noise(614, 5)
        threshold = 2200 + g.turn * 220
        for offset in range(5):
            year = g.turn * 5 + offset
            eligible = live & (self.contact <= year)
            open_raid = (self.cool <= year) & (rolls[:, 0, offset] <= 333333)
            chosen = pick[:, :, offset].masked_fill(~eligible, -1).argmax(1)
            demand = eligible & (chosen[:, None] == self.idx) & open_raid[:, None]
            fleet = g.starting + g.view(s.ships)
            defended = fleet * power >= threshold
            fee, refused = pick_payment(stock, net, demand, cost, defended, self.policy)
            hit = refused & ~defended
            loot = self.loot[band].minimum(stock.clamp_min(0)) * hit[:, :, None]
            loss = (
                fleet.minimum(
                    (threshold + power.clamp_min(1) - 1) // power.clamp_min(1)
                )
                * refused
            )
            loss = torch.where(defended, (loss + 3) // 4, loss)
            before = stock.clone()
            stock -= fee + loot
            g.error = g.error.maximum(
                (before - stock - fee - loot).abs().amax()
            ).maximum((-stock).clamp_min(0).amax())
            self.tribute += demand
            self.paid += demand & ~refused
            self.bill += fee.sum(2) // S
            self.raids += refused
            self.repelled += refused & defended
            self.looted += loot.sum(2) // S
            self.lost += loss
            g.losses(loss)
            # 600 days rounded to two annual pulses, longer for an active raid.
            self.cool = torch.where(
                demand.any(1), year + 2 + 3 * refused.any(1).long(), self.cool
            )

    def warning(self, g, c, live, power):
        self.rest = (self.rest - 1).clamp_min(0)
        self.shame = (self.shame - 1).clamp_min(0)
        self.ban = (self.ban - 1).clamp_min(0)
        if g.turn < 2:
            return
        # Proxy contested systems and holy settlements. Theses accumulate -75 each.
        colonies = g.view(g.e.s.worlds)
        border = self.near & (g.land >= self.disputed) & (~self.holy | (colonies > 1))
        count = g.view(c.yard.theses)
        self.offend = (self.offend - 5).clamp_min(0) + (count - self.last).clamp_min(
            0
        ) * 75
        self.last = count.clone()
        unhappy = (border * 200 + self.offend) > 99
        eligible = (
            live
            & unhappy
            & (self.rest == 0)
            & (self.contact <= g.turn * 5)
            & (c.fronts.stage[:, 2] == 0)[:, None]
        )
        chosen = g.noise(615, 1)[:, :, 0].masked_fill(~eligible, -1).argmax(1)
        demand = eligible & (chosen[:, None] == self.idx)
        fleet = g.starting + g.view(g.e.s.ships)
        strong = fleet * power * 7 // 10 >= 522746
        accept = demand & ((self.policy == 1) | ((self.policy == 0) & ~strong))
        refuse = demand & ~accept
        # One punitive expedition after a refusal. Cost and duration are scenario assumptions.
        loss = (
            fleet.minimum((75000 + power.clamp_min(1) - 1) // power.clamp_min(1))
            * refuse
        )
        g.losses(loss)
        comply = accept | (refuse & ~strong)
        cede = comply & border & (g.land > 1)
        g.land -= cede.long()
        g.neutral += cede.long()
        self.disputed += cede * 4
        self.demands += demand
        self.submit += accept
        self.cede += cede
        self.punish += refuse
        self.feloss += loss
        self.shame = torch.where(comply, 2, self.shame)
        self.ban = torch.where(comply & self.holy & ~border, 2, self.ban)
        self.rest = torch.where(demand, torch.where(accept, 2, 3), self.rest)

    def tick(self, g, c, live):
        power = c.power(g).clamp_min(1)
        self.levy(g, live, power)
        self.warning(g, c, live, power)
        c.wages = (c.wages - 36 * (self.shame > 0).flatten()[:, None]).clamp_min(0)
        c.fx[:, 0] -= 500 * (self.ban > 0).flatten()

    def metrics(self):
        return {
            k: getattr(self, k)
            for k in (
                "tribute",
                "paid",
                "bill",
                "raids",
                "repelled",
                "looted",
                "lost",
                "demands",
                "submit",
                "cede",
                "punish",
                "feloss",
            )
        }
