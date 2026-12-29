"""Separate pressure scenarios, in fleet equivalents. These magnitudes are experimental."""

import math

import torch

from .invasion61 import invade

NAMES = ("contingency", "prethoryn", "awakened")


def ordinary_wake(year, peak, roll, count=2):
    """Approximate the first eligible sleeper event with exponential clocks."""
    eligible = (year >= 2400) & (peak > 70000)
    if count not in (1, 2):
        raise ValueError("unsupported sleeper count")
    period = 50 if count == 1 else 75
    slow = round(-math.expm1(-count * 5 / period) * 1_000_000)
    fast = round(-math.expm1(-count * 10 / period) * 1_000_000)
    return eligible, eligible & (roll <= torch.where(peak > 120000, fast, slow))


def response(force, target, pact, first):
    """First-interval bound. Only the defender and its prior partners can arrive."""
    here = torch.arange(force.shape[1], device=force.device)[None, :] == target[:, None]
    partner = pact.gather(2, target[:, None, None].expand(-1, force.shape[1], 1))[
        :, :, 0
    ]
    return force * (here | partner | ~first[:, None])


class Fronts:
    def __init__(self, g, c, enabled):
        self.c = c
        z = g.hazard
        self.enabled = enabled
        self.hp = z.new_zeros((len(z), 3))
        self.stage = self.hp.clone()
        self.arrival = self.hp.clone()
        self.cleared = self.hp.clone()
        self.loss = self.hp.clone()
        self.aid = self.hp.clone()
        self.taken = self.hp.clone()
        self.delayed = self.hp.clone()
        self.strength = z.new_tensor([32000, 14000, 8500])
        self.growth = z.new_tensor([2500, 3100, 650])
        self.timing = torch.stack([c.arrival, (c.arrival + 6).clamp_max(54), z + 32], 1)
        self.factor = torch.stack([g.scale, g.scale, z + 1], 1)
        self.first_eligible = torch.zeros_like(z)
        self.peak = torch.zeros_like(z)
        if getattr(c, "sleepers", False):
            self.timing[:, 2] = -1
            # Two observed starting powers averaged. Map using 70 per 100 sim points.
            self.strength[2] = 522746 * 10 // 7

    def observe(self, g, fleet, power, live):
        if not self.enabled or not getattr(self.c, "sleepers", False):
            return
        year = 2200 + 5 * g.turn
        peak = (fleet * power * live).amax(1) * 7 // 10
        wait = (self.stage[:, 2] == 0) & live.any(1)
        self.peak = self.peak.maximum(peak * wait)
        eligible, triggered = ordinary_wake(
            year, peak, g.noise(232, 1)[:, 0, 0], getattr(self.c, "sleeper_count", 2)
        )
        self.first_eligible += year * (self.first_eligible == 0) * eligible * wait
        self.timing[:, 2] = torch.where(triggered & wait, g.turn, self.timing[:, 2])

    def arrive(self, g, active):
        fresh = (
            (self.timing == g.turn)
            & (self.stage == 0)
            & active[:, None]
            & (self.factor > 0)
        )
        if not self.enabled:
            fresh[:, 1:] = False
        self.stage += fresh
        self.arrival += fresh * (2200 + 5 * g.turn)
        self.hp += fresh * self.factor * self.strength
        g.hazard = self.hp.sum(1)
        self.c.start = self.arrival[:, 0]

    def battle(self, g, fleet, power, world, commit):
        # No deployed hull may be committed to two fronts or to home defense.
        active = (self.hp > 0) & (g.result == 0)[:, None]
        count = active.sum(1).clamp_min(1)
        sent = (fleet * commit // 100) * active.any(1)[:, None]
        rank = active.long().cumsum(1) - 1
        allot = (
            sent[:, :, None] // count[:, None, None]
            + (sent[:, :, None] % count[:, None, None] > rank[:, None, :])
        ) * active[:, None, :]
        g.error = g.error.maximum((allot.sum(2) - sent).abs().max())
        dead = sent * 0
        seized = sent * 0
        credit = sent * 0
        for i in range(3):
            target = g.noise(140 + i, 1)[:, 0, 0] % g.n
            left = (world - seized).clamp_min(0)
            if i == 2:
                target = left.argmax(1)
            target = torch.where(
                left.gather(1, target[:, None])[:, 0] > 0, target, left.argmax(1)
            )
            force = allot[:, :, i]
            if getattr(self.c, "local_response", False):
                first = (self.arrival[:, i] == 2200 + 5 * g.turn) & active[:, i]
                engaged = response(force, target, g.pact, first)
                # Distant fleets stay deployed. They cannot also fight at home.
                self.delayed[:, i] += (force - engaged).sum(1)
                force = engaged
            new, loss, damage, paid = invade(
                self.hp[:, i] * active[:, i],
                force,
                power,
                world,
                commit * 0 + 100,
                target,
                self.factor[:, i] * self.growth[i],
            )
            damage = damage.minimum(left)
            dead += loss
            seized += damage
            credit += paid
            self.loss[:, i] += loss.sum(1)
            self.aid[:, i] += paid.sum(1)
            self.taken[:, i] += damage.sum(1)
            won = active[:, i] & (new == 0)
            if i == 0:
                reveal = won & (self.stage[:, i] == 1)
                new += reveal * 16000 * g.scale
                self.c.broken += 4 * reveal + (won & ~reveal).long()
                won = won & ~reveal
                self.stage[:, i] += reveal
            elif i == 1:
                # Surviving infestations replenish the swarm until the queen is defeated.
                reveal = won & (self.stage[:, i] == 1)
                new += reveal * 8000 * g.scale
                new += damage.sum(1) * 600 * g.scale
                won = won & ~reveal
                self.stage[:, i] += reveal
            self.cleared[:, i] += won * (2205 + 5 * g.turn)
            self.stage[:, i] += won
            self.hp[:, i] = torch.where(active[:, i], new, self.hp[:, i])
        self.c.end = self.cleared[:, 0]
        g.hazard = self.hp.sum(1)
        return dead, seized, credit
