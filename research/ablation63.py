"""Paired, single-factor tests for the legacy behemoth reward model."""

import torch

from .congress62 import assign
from .council62 import Campaign
from .paths61 import BEAST, Paths
from .world61 import ENDS, Galaxy


class AuditPaths(Paths):
    def __init__(self, template, arm):
        super().__init__(template)
        self.arm = arm[:, None]
        self.tally = template.new_zeros((*template.shape, 4))
        self.at_gate = self.tally.clone()
        self.before_hatch = template.clone()

    def advance(self, **order):
        old = self.stage.clone()
        old_points, old_peak = self.points.clone(), self.peak.clone()
        if self.arm.shape[0] != old.shape[0]:
            raise ValueError("batch mismatch")
        food, metal, win = super().advance(**order)
        live = (self.route == BEAST) & order["alive"] & order["fund"] & ~order["breach"]
        growth = live & (old < 4)
        egg = (self.stage > old) & (old < 2) & live
        kill = growth * order["kills"] * 15
        hunt = growth * order["hunt"] * 700
        birth = egg * (2000 + old * 4000)
        feed = (self.points - old_points - kill - hunt - birth) * live
        amounts = torch.stack((kill, hunt, birth, feed), dim=-1)
        self.tally += amounts
        cuts = torch.where(self.arm == 1, hunt, 0) + torch.where(self.arm == 2, kill, 0)
        cuts += torch.where(self.arm == 3, birth - (150 + 1050 * old) * egg, 0)
        cuts += torch.where(self.arm == 4, feed, 0)
        cuts += torch.where(
            self.arm == 5, hunt + kill + feed + birth - (150 + 1050 * old) * egg, 0
        )
        self.points -= cuts
        self.peak = torch.where(
            live,
            old_peak.maximum((self.points[..., None] >= self.gates[2]).sum(-1)),
            self.peak,
        )
        first = live & (old_peak < 4) & (self.peak == 4)
        self.at_gate += first[..., None] * self.tally
        self.before_hatch += first & (self.stage < 2)
        return food, metal, win


def build(seats, model, seeds, arms, device, *, scale=1, arrival=40, campaign=Campaign):
    n = len(seats)
    if n != 16:
        raise ValueError("this protocol requires 16 seats")
    ix = torch.arange(len(seeds) * arms, device=device)
    indices = ix // arms
    layout = ix.new_tensor([assign(seats, z) for z in seeds])[indices]
    style, objective, pref = layout.unbind(-1)
    hive = torch.tensor(
        [[s["authority"] == "auth_hive_mind" for s in seats]], device=device
    )
    profiles = dict(
        enabled=True,
        bio=pref == 1,
        peaceful=style == 0,
        excluded=ix.new_tensor(
            [
                int(s["origin"] in ("origin_slavers", "origin_endbringers"))
                for s in seats
            ]
        ).bool(),
    )
    goals = [
        ("development", "research", "security", "development")[i]
        for i in objective.flatten().tolist()
    ]
    g = Galaxy(
        seats,
        [z for z in seeds for _ in range(arms)],
        arrival=60,
        profiles=profiles,
        device=device,
        goals=goals,
        scale=scale,
    )
    c = campaign(g, objective, style, pref, hive, ix * 0 + arrival, ix >= 0, model)
    return g, c, ix % arms


@torch.inference_mode()
def diagnose(seats, model, device="cuda"):
    labels = (
        "baseline",
        "no_hunt",
        "no_generic_kills",
        "event_costs",
        "no_meals",
        "only_birth",
        "early_alarm",
    )
    seeds = list(range(1437, 1461))
    g, c, arm = build(seats, model, seeds, len(labels), device)
    p = g.paths = AuditPaths(g.z, arm)
    for t in range(60):
        g.danger |= (arm == 6)[:, None] & (p.route == BEAST) & (p.stage >= 1) & g.alive
        g.step(c.plan(g))
        if (t + 1) % 12 == 0:
            print("year", 2200 + 5 * (t + 1), int((g.result > 0).sum()), flush=True)
        if (g.result > 0).all():
            break
    rows = []
    for i in range(g.batch):
        winners = torch.where(g.winners[i])[0].tolist()
        rows.append(
            dict(
                seed=seeds[i // len(labels)],
                arm=labels[i % len(labels)],
                winners=winners,
                routes=[int(p.route[i, j]) for j in winners],
                end=ENDS[int(g.result[i])],
                year=2200 + int(g.ended[i]) * 5,
                at_gate=p.at_gate[i].sum(0).tolist(),
                gates=int(((p.route[i] == BEAST) & (p.peak[i] == 4)).sum()),
                early=int(p.before_hatch[i].sum()),
            )
        )
    return dict(
        records=rows,
        violations=int(g.error),
        sources=["kills", "hunt", "birth", "feeding"],
    )
