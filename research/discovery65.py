"""Batched field-specific research offers. A topic uses a real cost and must clear every prerequisite group."""

import re

import torch

from .researchmap65 import closure

EFFECTS = "all_technology_research_speed empire_size_mult empire_size_pops_mult empire_size_colonies_mult empire_size_districts_mult empire_size_systems_mult country_naval_cap_add country_naval_cap_mult ships_upkeep_mult starbase_shipyard_build_speed_mult ship_fire_rate_mult planet_jobs_produces_mult planet_jobs_worker_produces_mult planet_jobs_upkeep_mult planet_stability_add planet_miners_minerals_produces_mult planet_technicians_energy_produces_mult planet_farmers_food_produces_mult planet_metallurgists_alloys_produces_mult station_gatherers_produces_mult station_researchers_produces_mult planet_researchers_upkeep_mult num_tech_alternatives_add country_resource_max_add planet_building_build_speed_mult founder_species_growth_mult robotic_pop_bonus_workforce_mult planet_pops_robotics_upkeep_mult planet_pops_cyborgs_upkeep_mult planet_pops_upkeep_mult country_unity_produces_mult country_tradition_cost_mult ship_weapon_damage country_physics_tech_research_speed country_society_tech_research_speed country_engineering_tech_research_speed".split()


def effect(mod):
    values = [
        round(mod.get(k, 0) * (1 if k.endswith("_add") else 1000)) for k in EFFECTS
    ]
    values[16] += round(mod.get("planet_technician_energy_produces_mult", 0) * 1000)
    values[12] += round(
        mod.get("worker_and_simple_drone_cat_bonus_workforce_mult", 0) * 1000
    )
    for i in (19, 20):
        values[i] += round(mod.get("stations_produces_mult", 0) * 1000)
    return values


def priority(bank):
    req = {k: [g[0] for g in x["req"] if g] for k, x in bank["tech"].items()}
    return set(closure("tech_mega_engineering", req, set())) | {
        x["tech"] for x in bank["mega"].values()
    }


def weapon(k):
    return int(
        bool(
            re.search(
                r"^tech_(lasers|shields|ship_armor|mass_drivers|plasma|strike_craft|missiles|energy_lance|torpedoes)_\d+$|^tech_(destroyers|cruisers|battleships|titans)$",
                k,
            )
        )
    )


class Science:
    def __init__(self, bank, g, start):
        table = bank["tech"]
        self.names = list(table)
        keys = {k: i for i, k in enumerate(table)}
        self.ids = keys
        n = len(table)
        seed = g.seed[:, None].expand_as(g.z).flatten()
        self.row = torch.arange(len(seed), device=seed.device)
        self.seed = seed * 17 + self.row % g.n
        self.mask = seed.new_tensor(
            [[t in known for t in table] for known in start]
        ).bool()[self.row % g.n]
        self.power = seed * 0
        self.value = seed * 0
        self.effects = seed.new_zeros((len(seed), len(EFFECTS)))
        self.sequence = []
        self.weapon = seed.new_tensor([weapon(k) for k in table])
        self.mod = seed.new_tensor([effect(t["mod"]) for t in table.values()])
        self.cost = seed.new_tensor([t["cost"] for t in table.values()])
        self.area = seed.new_tensor([t["area"] for t in table.values()])
        self.tier = seed.new_tensor([t["tier"] for t in table.values()])
        self.count = seed.new_zeros((len(seed), 18))
        self.count.scatter_add_(
            1, (self.area * 6 + self.tier).expand_as(self.mask), self.mask.long()
        )
        self.previous = self.area * 6 + (self.tier - 1).clamp_min(0)
        self.threshold = seed.new_tensor(
            [int(bank["tier"].get(str(t["tier"]), 0)) for t in table.values()]
        )
        self.require = []
        for i in range(max(len(t["req"]) for t in table.values())):
            rows = [
                (j, t["req"][i])
                for j, t in enumerate(table.values())
                if len(t["req"]) > i
            ]
            idx = seed.new_tensor([j for j, group in rows])
            opts = [
                seed.new_tensor(
                    [
                        keys.get(group[v], n) if v < len(group) else n
                        for j, group in rows
                    ]
                )
                for v in range(max(len(group) for j, group in rows))
            ]
            self.require.append((idx, opts))
        self.deck = []
        goals = priority(bank)
        for a in range(3):
            ids = [
                k
                for k, x in table.items()
                if x["area"] == a
                and x["cost"] > 0
                and x["tier"] > 0
                and x["weight"] > 0
                and not x["start"]
                and not k.startswith(
                    ("tech_cosmogenesis", "tech_lathe", "tech_arkship", "tech_fe_")
                )
            ]
            self.deck.append(
                (
                    seed.new_tensor([keys[t] for t in ids]),
                    torch.tensor([table[k]["weight"] for k in ids], device=seed.device),
                    seed.new_tensor([int(k in goals) for k in ids]),
                )
            )
        self.key = seed.new_tensor(
            [keys["tech_mega_engineering"]]
            + [keys[x["tech"]] for x in bank["mega"].values()]
        )
        self.roll = 0
        self.wonders = torch.zeros_like(seed, dtype=torch.bool)
        self.options = [
            (keys[x["tech"]], table[x["tech"]]["area"])
            for x in list(bank["mega"].values())[:2]
        ]
        self.held = seed.new_full((len(seed), 3), -1)
        self.first = seed * 0

    def valid(self):
        available = (~self.mask) & (self.count[:, self.previous] >= self.threshold)
        known = torch.cat([self.mask, self.mask[:, :1] & False], 1)
        for idx, opts in self.require:
            ok = known[:, opts[0]]
            for j in opts[1:]:
                ok = ok | known[:, j]
            available[:, idx] &= ok
        return available

    def tick(self, g, field, extra, active, lock):
        s = g.e.s
        for _ in range(3):
            self.roll += 1
            legal = self.valid()
            choices = []
            for area, (idx, w, route) in enumerate(self.deck):
                # Exponential race without replacement, keyed by seed/seat/technology.
                z = (
                    self.seed[:, None] * 48271
                    + (idx + 31) * 197761
                    + self.roll * 334467
                ) % 2147483647
                z = ((z ^ (z >> 13)) * 1103515245 + 12345) % 2147483647
                z = ((z ^ (z >> 16)) * 48271) % 2147483647
                value = (-torch.log((z.float() + 1) / 2147483648) / w).masked_fill(
                    ~legal[:, idx], float("inf")
                )
                v, columns = value.topk(4, largest=False)
                offer = idx[columns]
                score = (
                    route[columns] * 50
                    + self.weapon[offer] * (4 + 40 * (field[:, None] == 2))
                    + self.tier[offer] * 2
                )
                score.masked_fill_(~v.isfinite(), -1)
                score[:, 3].masked_fill_(extra == 0, -1)
                pick = score.argmax(1)
                selected = offer[self.row, pick]
                choices.append(torch.where(score[self.row, pick] >= 0, selected, -1))
            candidate = torch.stack(choices, 1)
            # Perk options bypass the zero draw weight, never price or prerequisites.
            for col, area in self.options:
                candidate[:, area] = torch.where(
                    self.wonders & legal[:, col], col, candidate[:, area]
                )
            self.held = torch.where(self.held < 0, candidate, self.held)
            selected = self.held.clamp_min(0)
            price = (
                self.cost[selected]
                * 100
                * (1000 + 2 * (s.size[:, None] - 100).clamp_min(0))
            )
            ok = (
                (self.held >= 0)
                & (s.research >= price)
                & active[:, None]
                & ~lock[:, None]
            )
            s.research -= price * ok
            s.tech_level += ok
            self.value += (self.cost[selected] * ok).sum(1)
            self.power += (self.weapon[selected] * ok).sum(1)
            self.effects += (self.mod[selected] * ok[:, :, None]).sum(1)
            for j in range(3):
                col = selected[:, j]
                self.mask[self.row, col] |= ok[:, j]
            self.count.scatter_add_(
                1, self.area[selected] * 6 + self.tier[selected], ok.long()
            )
            self.held.masked_fill_(ok, -1)
        self.first += (
            (self.first == 0) * self.mask[:, self.key[0]] * (2205 + 5 * g.turn)
        )
        s.techs = s.tech_level.sum(1) + s.yard.completed
