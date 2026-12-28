"""Synthetic planet construction queue simulator for strategy training.

Assumptions are deliberately stylized: months are discrete, one free worker is
needed by a new building, minerals and energy are paid when a queued job starts,
and output begins after its build time.  A finite horizon prices inventories,
housing congestion, queue delay, recycling, and wartime stock safety.  All
inputs are opening information; no game state, save, or future observation is
used.  The backend is numpy or cupy and the simulation is fully batched.
"""
import numpy as np

DOMAIN = "build"
NAMES = ("build_mine", "build_alloy_foundry", "build_research_lab",
         "build_housing", "recycle_building", "wait")
FEATURE_NAMES = ("idle_pops", "minerals", "energy", "alloys", "science",
                 "free_housing", "queue_months", "free_slots", "war_threat",
                 "horizon_months", "existing_buildings", "population",
                 "base_mineral_income", "base_energy_income")

_K = len(NAMES)
_COST_M = np.array([90, 125, 110, 70, 0, 0], np.float32)
_COST_E = np.array([12, 24, 30, 10, 0, 0], np.float32)
_COST_A = np.array([0, 18, 0, 0, 0, 0], np.float32)
_BUILD = np.array([6, 9, 8, 5, 2, 0], np.float32)


def _backend(xp):
    if not hasattr(xp, "asarray"):
        raise TypeError("xp must be numpy or cupy")
    return xp


def sample(xp, n, seed, shift=False):
    """Return ``(features, action_values, baseline)`` for *n* opening states.

    ``shift`` makes a harder held-out population (poorer stockpiles, more queue
    congestion and higher war pressure).  Random parameters are made by numpy
    and transferred once to *xp*; no backend RNG or per-sample loop is used.
    """
    xp = _backend(xp)
    if not isinstance(n, (int, np.integer)) or n < 1:
        raise ValueError("n must be a positive integer")
    rng = np.random.default_rng(seed)
    if shift:
        idle = rng.integers(0, 7, n)
        minerals = rng.uniform(55, 240, n)
        energy = rng.uniform(35, 170, n)
        alloys = rng.uniform(8, 100, n)
        free_house = rng.integers(0, 5, n)
        queue = rng.integers(5, 15, n)
        slots = rng.integers(0, 2, n)
        war = rng.uniform(.45, .98, n)
        horizon = rng.integers(20, 38, n)
    else:
        idle = rng.integers(1, 13, n)
        minerals = rng.uniform(120, 520, n)
        energy = rng.uniform(90, 300, n)
        alloys = rng.uniform(25, 210, n)
        free_house = rng.integers(0, 11, n)
        queue = rng.integers(0, 10, n)
        slots = rng.integers(0, 3, n)
        war = rng.uniform(.02, .72, n)
        horizon = rng.integers(28, 61, n)
    science = rng.uniform(20, 180, n)
    existing = rng.integers(0, 6, n)
    population = idle + rng.integers(10, 25, n)
    base_m = rng.uniform(5.0, 13.0, n).astype(np.float32)
    base_e = rng.uniform(3.0, 9.0, n).astype(np.float32)
    f = np.stack((idle, minerals, energy, alloys, science, free_house,
                  queue, slots, war, horizon, existing, population,
                  base_m, base_e), axis=1)
    f = xp.asarray(f, dtype=xp.float32)
    idle, minerals, energy, alloys, science, free_house = (f[:, i] for i in range(6))
    queue, slots, war, horizon, existing, population = (f[:, i] for i in range(6, 12))
    base_m, base_e = f[:, 12], f[:, 13]
    cm, ce, ca, bt = (xp.asarray(a, dtype=xp.float32) for a in (_COST_M, _COST_E, _COST_A, _BUILD))
    act = xp.arange(_K, dtype=xp.int32)[None, :]
    start = queue[:, None]
    done_at = start + bt[None, :]
    h = horizon[:, None]
    done_end = xp.maximum(h - done_at, 0.0)
    paid = (start < h).astype(xp.float32)
    is_build = (act < 4).astype(xp.float32)
    paid = paid * is_build
    mine = (act == 0).astype(xp.float32)
    alloy = (act == 1).astype(xp.float32)
    lab = (act == 2).astype(xp.float32)
    house = (act == 3).astype(xp.float32)
    recycle = (act == 4).astype(xp.float32)
    # Terminal balances and a month-by-month cash trace for deficit penalties.
    terminal_m = minerals[:, None] + h * (base_m[:, None] - 0.0) - paid * cm
    terminal_m += done_end * (mine * 9.0 + recycle * 45.0 - alloy * 4.0)
    terminal_e = energy[:, None] + h * base_e[:, None] - paid * ce - done_end * alloy * 1.0 - done_end * lab * 1.0
    terminal_a = alloys[:, None] - paid * ca + done_end * alloy * 3.0 + done_end * recycle * 20.0
    terminal_s = science[:, None] + done_end * lab * 6.0
    tmax = 60  # horizon is sampled in [20, 60), so this fixed axis is sufficient.
    t = xp.arange(tmax, dtype=xp.float32)[None, None, :]
    active = t < h[:, :, None]
    count = xp.maximum(t - done_at[:, :, None] + 1.0, 0.0) * active
    started = (t >= start[:, :, None]) & active
    bal_m = minerals[:, None, None] + (t + 1.0) * base_m[:, None, None] - started * is_build[:, :, None] * cm[None, :, None]
    bal_m += count * (mine[:, :, None] * 9.0 + recycle[:, :, None] * 45.0 - alloy[:, :, None] * 4.0)
    min_m = xp.min(xp.where(active, bal_m, xp.float32(1e6)), axis=2)
    bal_e = energy[:, None, None] + (t + 1.0) * base_e[:, None, None] - started * is_build[:, :, None] * ce[None, :, None]
    bal_e -= count * (alloy[:, :, None] + lab[:, :, None])
    min_e = xp.min(xp.where(active, bal_e, xp.float32(1e6)), axis=2)
    bal_a = alloys[:, None, None] - started * is_build[:, :, None] * ca[None, :, None]
    bal_a += count * (alloy[:, :, None] * 3.0 + recycle[:, :, None] * 20.0)
    min_a = xp.min(xp.where(active, bal_a, xp.float32(1e6)), axis=2)
    deficit = xp.maximum(-min_m, 0.0) + xp.maximum(-min_e, 0.0) + xp.maximum(-min_a, 0.0)
    completed = (done_end > 0).astype(xp.float32)
    housing = free_house[:, None] + completed * house * 5.0
    shortage = xp.maximum(population[:, None] * 0.62 - housing, 0.0)
    congestion = shortage * h * 0.9
    queue_cost = queue[:, None] * (mine + alloy + lab + house) * 0.35
    war_risk = war[:, None] * xp.maximum(32.0 - terminal_a, 0.0) * 0.75
    war_risk += war[:, None] * (1.0 - completed) * is_build * bt[None, :] * 0.45
    value = (terminal_m * 0.22 + terminal_e * 0.12 + terminal_a * 0.42 + terminal_s * 0.26
             + completed * (mine * 34.0 + alloy * 42.0 + lab * 38.0 + house * 25.0 + recycle * 14.0)
             - congestion - queue_cost - war_risk - deficit * 3.0)
    legal = xp.ones((n, _K), dtype=bool)
    legal[:, :4] = legal[:, :4] & (idle[:, None] >= 1) & (slots[:, None] >= 1)
    legal[:, :4] = legal[:, :4] & (minerals[:, None] >= cm[None, :4]) & (energy[:, None] >= ce[None, :4])
    legal[:, 1] &= alloys >= ca[1]
    legal[:, 4] &= existing >= 1
    legal[:, 5] = True
    value = xp.where(legal, value, -xp.inf)
    # A transparent opening-information heuristic: scarcity, congestion, and safety.
    hs = xp.stack((9.0 * (220.0 - minerals) / (cm[0] + 30.0),
                   3.0 * (150.0 - alloys) / (cm[1] + 35.0) - war * 2.0,
                   4.0 * (120.0 - science) / (cm[2] + 35.0),
                   5.0 * xp.maximum(population * .62 - free_house, 0.0) / (cm[3] + 25.0),
                   45.0 / (existing + 1.0) - war * 8.0, xp.zeros(n, dtype=xp.float32)), axis=1)
    hs = xp.where(legal, hs, -xp.inf)
    baseline = xp.argmax(hs, axis=1).astype(xp.int32)
    return f.astype(xp.float32), value.astype(xp.float32), baseline
