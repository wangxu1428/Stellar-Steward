"""Opt-in event model. Keep the archived 61/62 defaults for paired replay."""

import torch

from .council62 import Campaign
from .pact61 import treaties
from .paths61 import BEAST, Paths


def rounded(value, unit):
    return (value + unit // 2) // unit * unit


class EvidencePaths(Paths):
    """Naval capacity is the unit of completed bio hulls. No passive click credit."""

    def __init__(self, template):
        super().__init__(template)
        self.events = template.clone()
        self.growth = template.clone() + 1000
        self.size = template.clone()
        self.empires = template.clone() + template.shape[1]
        self.sources = template.new_zeros((*template.shape, 4))

    def record(self, g, delivered, share, home):
        live = g.alive & (g.result == 0)[:, None]
        bio = g.profiles["bio"]
        self.empires = live.sum(1, keepdim=True)
        users = (bio & live).sum(1, keepdim=True).clamp_min(1)
        build = ((70 - self.empires + 5) // 10 * 5).clamp_min(5)
        kill = ((7 * self.empires + 3 * users) // (6 * users)) * 3
        # Charge only against actual enemy casualties, with own fleet at home.
        killed = (g.war * (share * bio)[:, None, :]).sum(2) * (home > 0)
        eligible = live & (self.route == BEAST)
        ships = delivered * bio * 5 * build * eligible
        combat = killed * 5 * kill * eligible
        self.events = ships + combat
        self.sources[..., 0] += ships
        self.sources[..., 1] += combat
        self.size = g.view(g.e.s.size)

    def activity(self, b, kills, hunt):
        return self.events

    def projects(self, b, high):
        egg = b & ((self.stage == 0) | ((self.stage == 1) & (self.peak >= 1)))
        return egg, torch.zeros_like(egg)

    def award(self, born, meal, stage):
        egg = (350 - 25 * self.empires).clamp_min(150)
        birth = rounded(2000 - 50 * self.empires, 100).clamp_min(1000)
        self.sources[..., 2] += born * (stage == 0) * egg
        self.sources[..., 3] += born * (stage == 1) * birth
        return born * torch.where(stage == 0, egg, birth)

    def grow(self, pain):
        # Thousandths. Neutral approach and no unobserved transfer bonus by default.
        size = (1100 - self.size).clamp(100, 1000)
        self.hearts += pain * 60 * self.growth.clamp(0, 6550) * size // 1000
        return self.hearts >= 1200000

    def promote(self, active, tech):
        old = self.peak.clone()
        super().promote(active, tech)
        # A special project is approximated by a funded interval with research.
        allowed = torch.where(
            old < 2, self.stage.clamp_max(2), old + (active & (tech > 0)).long()
        )
        self.peak = torch.where(
            self.route == BEAST, self.peak.minimum(allowed), self.peak
        )


class Contact:
    """Constrain defensive commitments and keep ceasefires across intervals."""

    def __init__(self, g):
        self.rank = g.noise(88, g.n)
        self.cool = g.trust.clone()
        self.blocks = g.hazard.clone()
        self.pair_steps = g.hazard.clone()
        self.war_steps = g.hazard.clone()
        self.pact_steps = g.hazard.clone()

    def relations(self, g, live, offers, want, hazard):
        pair = (
            live[:, :, None]
            & live[:, None, :]
            & ~torch.eye(g.n, dtype=torch.bool, device=live.device)
        )
        opened = g.war & pair
        roll = g.noise(89, g.n).triu(1)
        carry = opened & ((roll + roll.transpose(1, 2)) <= 577200)
        ended = opened & ~carry
        self.cool = torch.where(ended, 2, (self.cool - 1).clamp_min(0))
        self.blocks += (want & (self.cool > 0) & pair).sum((1, 2))
        # One preferred partner per offer. A standing pact has priority.
        eligible = pair & ~opened & (self.cool == 0) & offers & offers.transpose(1, 2)
        value = (self.rank + 2000000 * g.pact).masked_fill(~eligible, -1)
        ask = eligible & torch.zeros_like(eligible).scatter_(
            2, value.argmax(2, keepdim=True), True
        )
        hostile = ((want & (self.cool == 0)) | carry) & pair
        trust, pact, can = treaties(live, ask, hostile, g.trust, g.pact, hazard)
        can &= self.cool == 0
        self.pair_steps += pair.sum((1, 2))
        self.pact_steps += pact.sum((1, 2))
        battle = can & hostile
        self.war_steps += (battle | battle.transpose(1, 2)).sum((1, 2))
        return trust, pact, can, hostile


class Scenario(Campaign):
    """Five-year envelope. Concurrent hubs share an offensive damage pool."""

    program_picks = 18
    path_class = EvidencePaths

    def __init__(self, g, *args):
        super().__init__(g, *args)
        g.paths = self.path_class(g.z)
        self.contact = Contact(g)
        self.events = self
        self.hub_peak = g.hazard.clone()
        self.first = g.z.clone()

    def prepare(self, g, live):
        pending = self.path == 0
        super().prepare(g, live)
        self.first += (pending & (self.path > 0)) * (2200 + 5 * g.turn)

    def record(self, g, delivered, share, home):
        g.paths.record(g, delivered, share, home)

    def relations(self, *args):
        return self.contact.relations(*args)

    def arrive(self, g, active):
        trigger = active & (g.turn == self.arrival) & (g.scale > 0) & (self.phase == 0)
        self.phase += trigger.long()
        self.start += trigger * (2200 + g.turn * 5)
        g.hazard = torch.where(trigger, 32000 * g.scale, g.hazard)

    def respond(self, g, hazard):
        live = hazard & (g.result == 0)
        hubs = live & (self.phase == 1)
        done = live & (self.phase == 5) & (g.hazard == 0)
        unit = (8000 * g.scale).clamp_min(1)
        # Never respawn a cleared hub even when pressure grows.
        destroyed = (4 - (g.hazard + unit - 1) // unit).clamp(0, 4)
        self.broken = (
            torch.where(hubs, self.broken.maximum(destroyed), self.broken) + done.long()
        )
        reveal = hubs & (g.hazard == 0)
        self.phase += 4 * reveal + done.long()
        g.hazard = torch.where(reveal, 16000 * g.scale, g.hazard)
        self.end += done * (2200 + (g.turn + 1) * 5)
        self.rally += live.long()
        self.hub_peak = self.hub_peak.maximum(hubs.long() * 4)
