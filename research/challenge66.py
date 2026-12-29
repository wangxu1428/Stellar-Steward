"""One ordinary adviser against six high-difficulty opponents. All figures are simulation proxies."""

import torch

from .congress62 import assign
from .evolve63 import BASE, GENES, decide
from .paths61 import BEAST
from .pressure66 import Neighbors
from .realm65 import Realm
from .world61 import Galaxy

ENEMIES = (1, 2, 3, 4, 7, 10)


def territory(seeds):
    # Four occupied systems each, then distribute the other 372 without a seat advantage.
    return 53 + (
        (torch.arange(7, device=seeds.device)[None, :] == seeds[:, None] % 7).long()
    )


class Pursuit:
    def __init__(self, g, mode):
        # 0 archived, 1 voidspawn only, 2 plus diplomatic reaction to hatching
        self.mode = mode
        self.spawn = g.hazard.clone()
        self.defeat = self.spawn.clone()
        self.loss = g.z.clone()
        self.chased = g.z.clone()
        self.blocked = g.z.clone()
        self.affected = g.z.bool() & False
        self.hatched = g.z.clone()
        self.pressure = g.z.clone()

    def alarm(self, g, live):
        return (
            live
            & (g.paths.route == BEAST)
            & (g.paths.stage >= 2)
            & (self.mode[:, None] == 2)
        )

    def strike(self, g, home, power, live):
        # A single moving threat, targeting a class IV proxy. No remote or deployed losses.
        p = g.paths
        candidate = (
            live
            & (p.route == BEAST)
            & (p.stage == 3)
            & (self.spawn[:, None] > 0)
            & (self.defeat[:, None] == 0)
        )
        rank = g.noise(226, 1).squeeze(-1).masked_fill(~candidate, -1)
        self.affected = candidate & (
            rank.argmax(1)[:, None] == torch.arange(g.n, device=home.device)
        )
        self.chased += self.affected
        # Bounded attrition, sensitivity scenario only. No documented ship exchange rate.
        loss = (
            home.minimum((3500 + power.clamp_min(1) - 1) // power.clamp_min(1))
            * self.affected
        )
        self.loss += loss
        return loss

    def resolve(self, g, live, special):
        p = g.paths
        beast = (p.route == BEAST) & live
        self.hatched += ((self.hatched == 0) & beast & (p.stage >= 2)) * (
            2205 + g.turn * 5
        )
        enabled = self.mode > 0
        created = (beast & (p.hearts >= 80000)).any(1) & (self.spawn == 0) & enabled
        self.spawn += created * (2205 + g.turn * 5)
        slayer = beast & (p.stage >= 5)
        self.defeat += (
            (self.defeat == 0) * slayer.any(1) * (self.spawn > 0) * (2205 + g.turn * 5)
        )
        rivals = (beast & (p.peak >= 4)).sum(1) > 1
        block = beast & enabled[:, None] & ((self.defeat == 0) | rivals)[:, None]
        self.blocked += special & block
        return special & ~block


class Small(Realm):
    rotation = -1
    sleepers = True
    local_response = True
    sleeper_count = 1

    def __init__(self, g, *args):
        super().__init__(g, *args)
        g.neutral = territory(g.seed)
        self.pursuit = Pursuit(g, self.mode)
        self.neighbors = Neighbors(g, self.choice)

    def prepare(self, g, live):
        super().prepare(g, live)
        # -10 stability on an affected colony, 666 days averaged over one interval.
        s = g.e.s
        self.wages -= (
            (60 * 666 * self.pursuit.affected.flatten())
            // (1800 * s.worlds.clamp_min(1))
        )[:, None]
        self.wages.clamp_min_(0)
        if self.incidents:
            self.neighbors.tick(g, self, live)

    def income(self, b, s, flow):
        super().income(b, s, flow)
        affected = (self.neighbors.shame > 0).flatten()[:, None]
        flow[:, 0, :, 5] = flow[:, 0, :, 5] * (100 - 33 * affected) // 100

    def relations(self, g, live, offers, want, hazard):
        # AI can respond, never force the human seat, break existing treaties or skip truces.
        ix = torch.arange(g.n, device=g.z.device)
        target = self.pursuit.alarm(g, live)
        valid = (
            target[:, None, :]
            & ~g.pact
            & (self.contact.cool == 0)
            & (ix[:, None] != ix[None, :])
        )
        strength = g.starting + g.view(g.e.s.ships)
        eligible = (
            valid
            & (strength[:, :, None] * 2 >= strength[:, None, :])
            & (strength > 0)[:, :, None]
        )
        rank = (g.paths.stage * 10 + g.paths.peak)[:, None, :].expand_as(eligible)
        aim = rank.masked_fill(~eligible, -1).argmax(2)
        pick = (ix[None, None, :] == aim[:, :, None]) & eligible
        action = pick.any(2) & live & (ix[None, :] > 0) & ~g.war.any(2)
        want = torch.where(action[:, :, None], pick, want)
        trust, pact, can, hostile = super().relations(g, live, offers, want, hazard)
        self.pursuit.pressure += (
            (can & hostile & target[:, None, :]) & (ix[None, :, None] > 0)
        ).sum(1)
        return trust, pact, can, hostile


def setup(
    inputs,
    model,
    bank,
    seeds,
    arms,
    *,
    player=0,
    scale=1,
    arrival=40,
    device="cuda",
    mode=2,
    incidents=True,
    choice=0,
):
    ids = (player, *ENEMIES)
    seats = [inputs[j] for j in ids]
    if [int(s["bonus"]) for s in seats] != [0] + [1] * 6 or len(set(ids)) != 7:
        raise ValueError("expected one unboosted human profile and six boosted rivals")
    ix = torch.arange(len(seeds) * arms, device=device)
    layout = ix.new_tensor([assign(seats, k) for k in seeds])[ix // arms]
    style, objective, pref = layout.unbind(-1)
    hive = ix.new_tensor([s["authority"] == "auth_hive_mind" for s in seats]).bool()[
        None, :
    ]
    profiles = dict(
        enabled=True,
        bio=pref == 1,
        peaceful=style == 0,
        excluded=ix.new_tensor(
            [s["origin"] in ("origin_slavers", "origin_endbringers") for s in seats]
        ).bool(),
    )
    goals = [
        ("development", "research", "security", "development")[j]
        for j in objective.flatten().tolist()
    ]
    g = Galaxy(
        seats,
        [k for k in seeds for _ in range(arms)],
        arrival=60,
        profiles=profiles,
        goals=goals,
        device=device,
        scale=scale,
    )
    cls = type(
        "Challenge",
        (Small,),
        dict(
            bank=bank,
            openings=seats,
            initial=[bank["initial"][i] for i in ids],
            mode=ix * 0 + mode,
            incidents=incidents,
            choice=ix * 0 + choice,
        ),
    )
    c = cls(g, objective, style, pref, hive, ix * 0 + arrival, ix >= 0, model)
    if not (
        (~c.treatment[:, 0]).all()
        and c.treatment[:, 1:].all()
        and (g.land + g.neutral).sum(1).eq(400).all()
    ):
        raise AssertionError("map or treatment")
    return g, c, ix


def panel_genes(g, ix, pool, players):
    if (
        len(pool) != 6
        or len(set(map(tuple, pool))) != 6
        or any(
            len(v) != len(BASE) or any(not 0 <= k <= m for k, m in zip(v, GENES))
            for v in pool + players
        )
    ):
        raise ValueError("invalid strategy roster")
    opponents = ix.new_tensor(pool)[
        (g.seed[:, None] + torch.arange(6, device=ix.device)) % 6
    ]
    return torch.cat([ix.new_tensor(players)[ix % len(players), None, :], opponents], 1)


@torch.inference_mode()
def play(
    inputs,
    model,
    bank,
    seeds,
    pool,
    players,
    *,
    mode=2,
    player=0,
    device="cuda",
    scale=1,
    arrival=40,
    controller=None,
    incidents=True,
    choice=0,
):
    if not players or not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("unique seeds and at least one strategy")
    g, c, ix = setup(
        inputs,
        model,
        bank,
        seeds,
        len(players),
        mode=mode,
        player=player,
        device=device,
        scale=scale,
        arrival=arrival,
        incidents=incidents,
        choice=choice,
    )
    genes = panel_genes(g, ix, pool, players)
    for _ in range(60):
        orders = decide(g, c, genes)
        if controller is not None:
            changes = controller(g.observe(), g.turn, ix % len(players))
            for key, value in changes.items():
                if key not in orders or value.shape != ix.shape:
                    raise ValueError("one player order per game")
                orders[key][:, 0] = torch.where(value >= -1, value, orders[key][:, 0])
        g.step(orders)
    p = c.pursuit
    if (
        int(g.error)
        or not torch.equal(c.neural_calls, c.turns)
        or not (g.result > 0).all()
        or ((g.land + g.neutral).sum(1) > 400).any()
    ):
        raise RuntimeError("broken simulation invariant")
    keys = [
        "seed",
        "arm",
        "code",
        "victor",
        "alive",
        "year",
        "points",
        "gap",
        "path",
        "stage",
        "spawn",
        "slain",
        "hatched",
        "pursued",
        "loss",
        "attacks",
        "blocked",
        "beast_win",
        "stars",
        "weapons",
        "tech",
        "picks",
        "fleet",
        "calls",
        "beast_player",
        "hatch_player",
        "chase_player",
    ]
    sole = g.winners.sum(1) == 1
    victor = torch.where(sole, g.winners.long().argmax(1), -1)
    matrix = torch.stack(
        [
            g.seed,
            ix % len(players),
            g.result,
            victor,
            g.alive[:, 0],
            2200 + g.ended * 5,
            g.score[:, 0],
            g.score[:, 0] - g.score[:, 1:].masked_fill(~g.alive[:, 1:], 0).amax(1),
            g.paths.route[:, 0],
            g.paths.stage[:, 0],
            p.spawn,
            p.defeat,
            (p.hatched > 0).sum(1),
            p.chased.sum(1),
            p.loss.sum(1),
            p.pressure.sum(1),
            p.blocked.sum(1),
            ((g.paths.route == BEAST) & g.winners).any(1) & (g.result == 5),
            g.land[:, 0],
            g.view(c.science.power)[:, 0],
            g.view(g.e.s.techs)[:, 0],
            g.view(g.e.s.picks)[:, 0],
            (g.starting + g.view(g.e.s.ships))[:, 0],
            c.neural_calls.sum(1),
            g.paths.route[:, 0] == BEAST,
            p.hatched[:, 0],
            p.chased[:, 0],
        ],
        1,
    )
    metrics = c.neighbors.metrics()
    names = list(metrics)
    if not torch.equal(
        metrics["paid"] + metrics["raids"], metrics["tribute"]
    ) or not torch.equal(metrics["submit"] + metrics["punish"], metrics["demands"]):
        raise ArithmeticError("unresolved demand")
    for prefix, fn in [("player_", lambda v: v[:, 0]), ("all_", lambda v: v.sum(1))]:
        keys.extend(prefix + k for k in names)
        matrix = torch.cat(
            [matrix, torch.stack([fn(v) for v in metrics.values()], 1)], 1
        )
    return [dict(zip(keys, row, strict=True)) for row in matrix.tolist()]
