"""合成科研路线选择器。假设三学科科研独立、科技按费用/速度完成，解锁收益从完成后计入有限战略窗口；抽取权重和前置概率只表示可达性，不模拟真实游戏数据。"""
import numpy as np

DOMAIN = 'tech'
NAMES = ('经济基础', '科研扩张', '关键前置', '舰队升级', '稀有资源', '快速回报')
FEATURE_NAMES = ('战略窗口月', '规模修正', '物理速度', '工程速度', '社会速度') + tuple(
    f'{name}_{field}' for name in NAMES for field in
    ('费用', '抽取权重', '前置可达率', '关键解锁值', '月度回报', '时间紧迫度', '可选'))


def sample(xp, n, seed, shift=False):
    """返回开局可见特征、路线净价值及强启发式基线；shift生成较晚期/低速/高规模留出局势。"""
    r = np.random.default_rng(seed)
    # 仅由标准 NumPy 产生固定种子参数，再转到调用者数组后端。
    late = 1.0 if shift else 0.0
    horizon = np.clip(r.lognormal(4.15 - .34 * late, .48, n), 12, 180)
    scale = np.clip(r.lognormal(.20 + .35 * late, .42, n), .65, 3.6)
    rates = np.clip(r.lognormal(4.9 - .28 * late, .48, (n, 3)), 45, 500)
    cost = np.clip(r.lognormal(7.05 + .12 * late, .40, (n, 6)), 650, 4200)
    weight = r.lognormal(0, .65, (n, 6))
    prereq = np.clip(r.beta(4 - late, 2 + late, (n, 6)), .08, .99)
    unlock = r.lognormal(3.15, .65, (n, 6))
    monthly = r.lognormal(1.25, .68, (n, 6))
    urgency = np.clip(r.beta(2.0, 2.3, (n, 6)), .03, .98)
    legal = r.random((n, 6)) > (.15 + .12 * late)
    legal[:, 0] = True
    # Ensure each action family appears often enough in training, while keeping legal masks meaningful.
    area = np.array([2, 0, 1, 1, 2, 0])
    X = np.empty((n, 5 + 42), np.float32)
    X[:, 0] = horizon
    X[:, 1] = scale
    X[:, 2:5] = rates
    block = np.stack((cost, weight, prereq, unlock, monthly, urgency, legal), axis=2)
    X[:, 5:] = block.reshape(n, 42)
    dev = xp.asarray
    xf = dev(X, dtype=xp.float32)
    h, sc, sr = xf[:, 0:1], xf[:, 1:2], xf[:, 2:5]
    b = xf[:, 5:].reshape(n, 6, 7)
    c, w, p, u, y, urgent, ok = (b[:, :, i] for i in range(7))
    speed = sr[:, area]
    # Tier/empire-size cost scaling and time remaining after project completion.
    months = xp.minimum(h, c * sc / xp.maximum(speed, 1.0))
    remaining = xp.maximum(h - months, 0.0)
    access = p * (w / (1.0 + w))
    # Broad unlock value pays off over future projects; recurring outputs accrue only after completion.
    strategic = access * (u * (0.55 + 0.9 * urgent) + y * remaining * (0.45 + 0.55 * urgent))
    opportunity = c * sc / xp.maximum(speed, 1.0) * (0.42 + .18 * urgent)
    vals = strategic - opportunity
    vals = xp.where(ok > .5, vals, -xp.inf).astype(xp.float32)
    # Transparent ROI heuristic uses currently known speed/cost, feasibility and discounted post-completion flow.
    base_score = xp.where(ok > .5, (access * (u + .55 * y * remaining) / (1.0 + months / xp.maximum(h, 1.0))) - opportunity, -xp.inf)
    baseline = xp.argmax(base_score, axis=1).astype(xp.int32)
    return xf, vals, baseline
