"""合成的群星战争经济奖励器。

假设开局已经知道双方舰队规模、库存、收入、船坞和补员条件；未来的战斗、
损失和贸易结果都由一个 18 个月的简化流量模型演算。合金按舰船成本计价，
巨型船坞提供额外吞吐，封锁产生战争目标进度，维护和战损消耗资源。模型是
用于 CUDA 策略训练的合成近似，不读取游戏、存档或真实经济数据。
"""
import numpy as np

DOMAIN = "war"
NAMES = ("hold_defense", "attack", "repair", "reinforce", "blockade",
         "mobilize", "trade", "delay")
FEATURE_NAMES = ("own_fleet", "enemy_fleet", "alloy_stock", "alloy_income",
                 "energy_stock", "energy_income", "maintenance", "shipyards",
                 "mega_dock", "repair_capacity", "blockade_value", "trade_price",
                 "manpower", "readiness", "war_exhaustion", "front_distance")


def sample(xp, n, seed, shift=False):
    """Return ``(features, values, baseline)`` for *n* opening situations.

    ``xp`` may be NumPy or CuPy. Random parameters are made by NumPy only, then
    transferred to ``xp``; reward calculations stay vectorized on that backend.
    ``values`` contains one 18-month utility per action and illegal actions are
    ``-xp.inf``. ``baseline`` is a legal, opening-information-only heuristic.
    """
    if isinstance(n, bool) or int(n) != n or n < 0:
        raise ValueError("n must be a non-negative integer")
    n = int(n)
    rng = np.random.default_rng(seed)
    hard = 1.0 if not shift else 1.35

    def u(lo, hi):
        return xp.asarray(rng.uniform(lo, hi, n).astype(np.float32))

    own = u(45, 180)
    enemy = own * xp.asarray(rng.uniform(.78 * hard, 1.42 * hard, n).astype(np.float32))
    alloy = u(260 / hard, 1700 / hard)
    alloy_income = u(8 / hard, 34 / hard)
    energy = u(180 / hard, 1550 / hard)
    energy_income = u(10 / hard, 43 / hard)
    upkeep = u(5, 19 * hard)
    docks = xp.asarray(rng.integers(1, 5, n, dtype=np.int16))
    mega = xp.asarray(rng.binomial(1, .28 if not shift else .18, n).astype(np.float32))
    repair = u(.025 / hard, .095 / hard)
    blockade_value = u(.25, 1.25)
    trade_price = u(.65, 1.55 * hard)
    manpower = u(.25, .98 / hard)
    readiness = u(.58 / hard, .99 / hard)
    exhaustion = u(.04 * hard, .48 * hard)
    distance = u(.45, 2.0 * hard)
    features = xp.stack((own, enemy, alloy, alloy_income, energy, energy_income,
                         upkeep, docks, mega, repair, blockade_value, trade_price,
                         manpower, readiness, exhaustion, distance), axis=1).astype(xp.float32)

    # Action coefficients are constants, while every state quantity is per sample.
    commit = xp.asarray(np.array((.06, .88, .18, .52, .72, .38, .10, .015), np.float32))[None, :]
    reinf_mult = xp.asarray(np.array((0, .08, .05, 1.0, .16, .48, 0, 0), np.float32))[None, :]
    repair_mult = xp.asarray(np.array((0, 0, .95, .22, 0, 0, 0, .35), np.float32))[None, :]
    blockade_mult = xp.asarray(np.array((0, 0, 0, .12, 1.0, .20, 0, 0), np.float32))[None, :]
    trade_mult = xp.asarray(np.array((0, 0, 0, 0, 0, 0, 1.0, 0), np.float32))[None, :]
    mobilize_mult = xp.asarray(np.array((0, 0, 0, 0, 0, 1.0, 0, 0), np.float32))[None, :]
    delay_mult = xp.asarray(np.array((0, 0, 0, 0, 0, 0, 0, 1.0), np.float32))[None, :]

    k = len(NAMES)
    horizon = 18
    ship_cost = xp.asarray(92.0, dtype=xp.float32)
    throughput = docks[:, None] * (1.0 + 2.5 * mega[:, None]) * (1.0 + .35 * mobilize_mult)
    possible = xp.minimum(alloy[:, None] / ship_cost, throughput * horizon * .42)
    reinforcement = possible * reinf_mult
    repair_gain = xp.minimum(1.05, repair[:, None] * horizon * 1.8 * repair_mult)
    stock = xp.broadcast_to(alloy[:, None], (n, k)).copy() - reinforcement * ship_cost
    energy_left = xp.broadcast_to(energy[:, None], (n, k)).copy()
    progress = xp.zeros((n, k), dtype=xp.float32)
    casualties = xp.zeros((n, k), dtype=xp.float32)
    blockade = xp.zeros((n, k), dtype=xp.float32)
    for month in range(horizon):
        frac = xp.asarray(1.0 - np.exp(-.14 * (month + 1)), dtype=xp.float32)
        active_reinf = reinforcement * frac
        condition = readiness[:, None] + (1.0 - readiness[:, None]) * repair_gain * frac
        mobilized = manpower[:, None] * .24 * mobilize_mult * frac
        power = own[:, None] * (condition + mobilized) + active_reinf
        pressure = enemy[:, None] * (1.0 + .012 * month) * (1.0 + .34 * exhaustion[:, None])
        ratio = power / (pressure + 1.0)
        progress += commit * ratio * (.058 * (1.0 - .12 * exhaustion[:, None]))
        casualties += commit * power * (.0018 + .0045 * pressure / (power + pressure + 1.0))
        blockade += blockade_mult * ratio * (.036 * (1.0 - .15 * exhaustion[:, None]))
        maint = upkeep[:, None] * (.62 + .55 * commit) + power * .0035
        trade_gain = trade_mult * energy[:, None] / xp.maximum(trade_price[:, None], .2) * .006
        stock += alloy_income[:, None] - maint * .72 + trade_gain
        energy_left += energy_income[:, None] - 2.2 * commit - 3.0 * mobilize_mult - 4.0 * trade_mult

    victory = 42.0 * xp.tanh((progress - .55) * 1.8)
    economic = .014 * stock + .006 * energy_left
    delay_cost = delay_mult * enemy[:, None] * (.012 * horizon) * (1.0 + exhaustion[:, None])
    values = (100.0 * progress + 45.0 * blockade + victory + economic
              - .34 * casualties - delay_cost
              - 7.0 * exhaustion[:, None] * commit * horizon
              - .18 * distance[:, None] * commit * horizon).astype(xp.float32)

    legal = xp.ones((n, k), dtype=bool)
    legal[:, 1] = own >= enemy * .20
    legal[:, 2] = readiness < .985
    legal[:, 3] = (alloy >= ship_cost) & (docks >= 1)
    legal[:, 4] = (own >= enemy * .27) & (readiness >= .52)
    legal[:, 5] = (manpower < .95) & (energy >= 100.0)
    legal[:, 6] = energy >= 100.0
    values = xp.where(legal, values, -xp.inf).astype(xp.float32)

    ratio0 = own / (enemy + 1.0)
    baseline = xp.zeros(n, dtype=xp.int32)
    baseline = xp.where((readiness < .72) & legal[:, 2], 2, baseline)
    baseline = xp.where((alloy < 360.0) & legal[:, 6], 6, baseline)
    baseline = xp.where((ratio0 < .84) & legal[:, 3], 3, baseline)
    baseline = xp.where((ratio0 > 1.12) & legal[:, 4], 4, baseline)
    baseline = xp.where((ratio0 > 1.55) & legal[:, 1], 1, baseline)
    baseline = xp.asarray(baseline, dtype=xp.int32)
    return features, values, baseline
