"""Optional rival endgames. Currency production and combat are scenario proxies.

One strategic action covers five years. Funding moves to locked project escrow.
Local data check: common/crisis_levels, common/megastructures (4.6).
"""

import torch

NORMAL, NEMESIS, GENESIS, BEAST = range(4)
NAMES = ("regular", "nemesis", "cosmogenesis", "behemoth")
THRESHOLDS = (
    (1000, 2000, 5000, 10000),
    (4000, 10000, 22000, 60000),
    (2000, 6000, 18000, 45000),
)
ENGINE = (20000, 30000, 40000, 50000)


def eligibility(
    perks, independent, office, excluded, peaceful, bio, wild, restricted, dlc
):
    """Scenario flags, with office covering custodian or emperor. Exceptional origins omitted."""
    basic = (perks >= 3) & independent & ~office & ~excluded
    return (
        torch.stack(
            (
                basic & ~wild & ~peaceful & ~restricted,
                basic & ~wild,
                basic & bio & ~peaceful,
            ),
            -1,
        )
        & dlc
    )


class Paths:
    def __init__(self, template):
        for field in (
            "route points peak stage clock food metal dark loaded hearts spent_food "
            "spent_metal spent_dark casualties"
        ).split():
            setattr(self, field, torch.zeros_like(template))
        self.gates = template.new_tensor(THRESHOLDS)
        self.cost = template.new_tensor(ENGINE)
        self.core = template.bool() & False

    def enter(self, requested, legal, alive):
        valid = legal.gather(2, (requested - 1).clamp(0, 2).unsqueeze(-1)).squeeze(-1)
        accept = valid & alive & (requested > 0) & (requested <= 3) & (self.route == 0)
        self.route = torch.where(accept, requested, self.route)

    def activity(self, b, kills, hunt):
        return b * (kills * 15 + hunt * 700) * (self.stage < 4)

    def rivals(self, alive, g, kills, captured, tech, science):
        self.points += (kills * 45 + captured * 800) * (alive & (self.route == NEMESIS))
        self.points += g * (tech * 800 + science * 250)

    def projects(self, b, high):
        return b & (self.stage < 2), b & (self.stage == 2) & ~high

    def award(self, born, meal, stage):
        return born * (2000 + stage * 4000) + meal * 5000

    def grow(self, pain):
        self.hearts += pain.long()
        return self.hearts >= 3

    def needle_ready(self):
        return self.peak >= 4

    def promote(self, active, tech):
        thresholds = self.gates[(self.route - 1).clamp_min(0)]
        self.peak = self.peak.maximum((self.points[..., None] >= thresholds).sum(-1))

    def advance(
        self,
        *,
        alive,
        fund,
        bio,
        food,
        metal,
        tech,
        science,
        kills,
        captured,
        consumed,
        worlds,
        might,
        breach,
        black_hole,
        hunt,
    ):
        """food and metal are available whole units. Return debits and terminal candidates."""
        active = alive & fund & ~breach
        n = (self.route == NEMESIS) & active
        g = (self.route == GENESIS) & active
        b = (self.route == BEAST) & active
        # Opponent losses and actual occupations, never clicks, generate menace.
        self.rivals(alive, g, kills, captured, tech, science)
        self.points += self.activity(b, kills, hunt)
        self.dark += consumed * 10000 * n + (tech * 25 + science * 10) * g
        stage = self.stage.clone()
        # Only the precursor can pay. No reuse of construction time on the next stage.
        high = self.peak >= 4
        needle = g & self.needle_ready() & (stage == 0)
        egg, feeding = self.projects(b, high)
        food_goal = (
            (50000 + stage * 50000) * egg + feeding * 10000 + needle * bio * 25000
        )
        metal_goal = needle * (50000 - bio.long() * 25000)
        paid_food = food.minimum((food_goal - self.food).clamp_min(0))
        paid_metal = metal.minimum((metal_goal - self.metal).clamp_min(0))
        self.food += paid_food
        self.metal += paid_metal
        self.spent_food += paid_food
        self.spent_metal += paid_metal

        engine = n & high & (stage < 4)
        dark_cost = engine * self.cost[stage.clamp_max(3)] + needle * 1000
        ready = (
            (self.food >= food_goal)
            & (self.metal >= metal_goal)
            & (self.dark >= dark_cost)
            & (~needle | (self.points >= 17500))
        )
        working = (egg | engine | needle) & ready
        # Each interval adds 1800 days, with a rounded-up final interval.
        self.clock += working.long() * 1800
        built = working & (self.clock >= torch.where(needle, 4800, 3600))
        meal = feeding & ready
        self.clock.masked_fill_(built, 0)
        self.dark -= built * dark_cost
        self.spent_dark += built * dark_cost
        self.food -= (built | meal) * food_goal
        self.metal -= built * metal_goal
        self.points += self.award(built & egg, meal, stage)
        self.points -= (built & needle) * 17500
        self.stage += built.long()

        # Needle visits colonies before the capital, then must reach a black hole.
        travel = g & (stage == 1)
        remaining = (worlds - 1 - self.loaded).clamp_min(0)
        self.loaded += travel * remaining.clamp_max(3)
        self.core |= travel & (remaining == 0)
        self.stage += (self.core & travel).long()
        # Transfer, survive growing pains, defeat a nontrivial final opponent.
        link = b & high & (stage == 2)
        pain = b & (stage == 3)
        self.stage += (link | (pain & self.grow(pain))).long()
        boss = b & (stage == 4) & hunt & (might >= 3500)
        self.stage += boss.long()
        self.promote(active, tech)
        won = (
            (n & (self.stage == 4))
            | (g & (stage == 2) & self.core & black_hole)
            | (b & (stage == 5) & hunt)
        )
        return paid_food, paid_metal, won
