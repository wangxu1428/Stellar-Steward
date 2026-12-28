"""Synthetic, opening-information-only ship fitting rewards.

Assume repeated engagements have shield/armor/hull layers, tracking reduces
evasion, range gates contact, point defense intercepts missiles, and losses
reduce later firepower. Four weapon doctrines trade penetration, range, cost,
and tech access. This is a smooth training proxy, not a game rules simulator.
"""
import numpy as np

DOMAIN = 'ships'
NAMES = ('kinetic_lance', 'plasma_breaker', 'missile_swarm',
         'disruptor_raiders', 'screened_broadsides')
FEATURE_NAMES = ('enemy_shield_frac', 'enemy_armor_frac', 'enemy_evasion',
                 'enemy_point_defense', 'engagement_range', 'friendly_range',
                 'tech_tier', 'alloy_budget', 'starting_hulls',
                 'enemy_firepower', 'engagement_steps', 'tech_kinetic',
                 'tech_plasma', 'tech_missiles', 'tech_disruptors', 'tech_pd')


def sample(xp, n, seed, shift=False):
    """Return opening features, per-loadout utility, and a feasible heuristic.

    Generated scenarios are dimensionless. No hidden outcomes are features;
    utility projects expected damage and own-fleet attrition over fixed steps.
    """
    r = np.random.default_rng(seed)
    def u(a, b): return r.uniform(a, b, n).astype(np.float32)
    if shift:
        shield, armor = u(.08, .78), u(.12, .82)
        evasion, pd, distance = u(.12, .72), u(.05, .85), u(.3, 1.4)
        tier, budget, hulls = r.integers(0, 4, n), u(18, 85), u(3, 18)
        threat, steps = u(.45, 1.35), r.integers(5, 15, n)
    else:
        shield, armor = u(.18, .68), u(.18, .68)
        evasion, pd, distance = u(.04, .5), u(.02, .6), u(.25, 1.2)
        tier, budget, hulls = r.integers(0, 4, n), u(25, 110), u(4, 22)
        threat, steps = u(.3, 1.05), r.integers(6, 13, n)
    # Keep composition physically meaningful while retaining armor/hull mass.
    total = shield + armor
    shield, armor = shield / np.maximum(total, 1) * .82, armor / np.maximum(total, 1) * .82
    tech = np.stack([tier >= 0, tier >= 1, tier >= 1, tier >= 2, tier >= 1], 1)
    raw = np.stack([shield, armor, evasion, pd, distance,
                    u(.55, 1.25), tier.astype(np.float32), budget, hulls,
                    threat, steps.astype(np.float32), *[tech[:, i].astype(np.float32) for i in range(5)]], 1).astype(np.float32)
    f = xp.asarray(raw)
    # Loadout weapon properties: damage, shield bypass, armor bypass, tracking,
    # reach, missile flag, own protection, alloy cost, technology column.
    dmg = xp.asarray([1.05, 1.0, 1.24, .78, .92], dtype=xp.float32)
    sb = xp.asarray([.05, .08, .0, .86, .10], dtype=xp.float32)
    ab = xp.asarray([.18, .68, .22, .78, .24], dtype=xp.float32)
    tr = xp.asarray([.28, .20, .48, .62, .42], dtype=xp.float32)
    reach = xp.asarray([1.05, .92, 1.35, .72, 1.12], dtype=xp.float32)
    missile = xp.asarray([0, 0, 1, 0, 0], dtype=xp.float32)
    guard = xp.asarray([.08, .05, .02, .02, .48], dtype=xp.float32)
    cost = xp.asarray([5.2, 6.4, 4.8, 4.0, 6.8], dtype=xp.float32)
    gate = xp.asarray([0, 1, 2, 3, 4], dtype=xp.int32)
    legal = f[:, 11:16] > .5
    # Accuracy combines base hit, tracking versus evasion, and range falloff.
    hit = xp.clip(.72 + tr[None, :] * .52 - f[:, 2:3] * (1 - tr[None, :]), .12, .98)
    range_factor = xp.clip(1.12 - xp.maximum(f[:, 4:5] - reach[None, :] * f[:, 5:6], 0) * .78, .12, 1.0)
    pd_survival = 1 - missile[None, :] * f[:, 3:4] * .72
    # Damage is allocated to three target layers; bypass fractions skip layers.
    shield_d = (1 - sb[None, :]) * (1 - f[:, 0:1])
    armor_d = (1 - ab[None, :]) * (1 - f[:, 1:2]) * .82
    hull_d = .48 + .52 * (sb[None, :] + ab[None, :] - sb[None, :] * ab[None, :])
    damage = dmg[None, :] * hit * range_factor * pd_survival * (shield_d + armor_d + hull_d)
    ships = xp.minimum(f[:, 8:9], xp.maximum(1, xp.floor(f[:, 7:8] / cost[None, :])))
    # Fixed-time rollout: each step fires with surviving hulls, and incoming
    # pressure removes hulls according to doctrine protection and budget scale.
    alive = ships
    dealt = xp.zeros_like(alive)
    for t in range(14):
        active = (t < f[:, 10:11]).astype(xp.float32)
        dealt = dealt + active * alive * damage
        incoming = f[:, 9:10] * (1 - guard[None, :]) / xp.maximum(ships, 1) * .075
        alive = xp.maximum(0, alive - active * incoming)
    # Reward values sustained enemy damage, surviving fleet, and economic cost.
    values = dealt + .42 * alive - .085 * ships * cost
    values = xp.where(legal, values, -xp.inf).astype(xp.float32)
    # Simple feasible doctrine heuristic: maximize damage efficiency adjusted
    # for opening layer, range, and missile defense, among unlocked options.
    heuristic = damage / cost[None, :] + .12 * (1 - f[:, 0:1]) * sb[None, :]
    heuristic = heuristic + .08 * range_factor - .16 * missile[None, :] * f[:, 3:4]
    baseline = xp.argmax(xp.where(legal, heuristic, -xp.inf), axis=1).astype(xp.int32)
    return f.astype(xp.float32), values, baseline
