"""Learn a small policy over visible resource deficits and current technology offers.

All candidates in a generation face the same episodes. The random tape stays in
dynamic28. The decision callable receives only View and the known window length.
"""
import json
from pathlib import Path
import numpy as np
from . import dynamic28 as sim

PARAMETERS = ('war_months', 'war_tail', 'early_reserve', 'late_reserve',
              'forge_card', 'lab_card', 'alloy_weight', 'staff_weight',
              'efficiency', 'forge_bias', 'reserve_bias', 'danger')
LOW = np.array([10., 0., -80., -80., .20, .20, .35, 0., -.15, -.3, -90., 0.])
HIGH = np.array([105., 28., 520., 320., 1.7, 1.7, 1.65, 1.25, .6, .6, 100., 3.])
START = np.array([35., 5., 65., 0., 1., 1., 1., 1., .15, 0., 0., 1.])
SCALE = (HIGH - LOW) * .22

# In units of workforce-months, matching dynamic28.advance. Verify if payoffs change.
FORGE = np.zeros(17)
FORGE[[4, 8, 16]] = [2/3, 1/3, 4/3]
LAB = np.zeros(17)
LAB[[1, 2]] = [5/4, 7/4]
for _a in (LOW, HIGH, START, SCALE, FORGE, LAB):
    _a.flags.writeable = False


def decide(v, window, w):
    (duration, tail, early, late, industry, lab, rate, discount, efficiency,
     bias, intercept, urgency) = w
    rem = v.left
    f, r = sim.gaps(v)
    active = np.minimum(rem, np.maximum(tail, duration-v.age))*v.war/3
    prior = early*(rem/240) + late*(1-rem/240)
    danger = np.maximum(0, (v.war-v.forge)*min(rem, 24) - v.alloy)/3
    a = f/3 + np.where(v.war > 0, active, prior) + intercept + danger*urgency
    b = r/4
    staff = max(0, rem-12)
    future = max(0, rem-window)

    def choose(card):
        da = FORGE[card]*future
        dr = LAB[card]*future
        x = (a-da*industry)*rate
        y = b-dr*lab
        benefit = (da+dr)*efficiency + da*bias
        invest_lab = np.maximum(x, y-discount*staff)
        invest_forge = np.maximum(x-rate*discount*staff, y)
        return np.minimum(invest_lab, invest_forge)-benefit, x > y

    visible = v.cards & 31
    science_score, job0 = choose(sim._PICK_TABLE[visible])
    supply_score, job1 = choose(sim._PICK_TABLE[visible+32])
    supply = supply_score < science_score
    return 2*supply.astype(np.int64) + np.where(supply, job1, job0)


class Policy:
    def __init__(self, weights, window):
        self.w = np.array(weights, dtype=np.float64, copy=True)
        if (self.w.shape != LOW.shape or not np.isfinite(self.w).all() or
                (self.w < LOW).any() or (self.w > HIGH).any()):
            raise ValueError("invalid search policy")
        if type(window) is not int or not 1 <= window <= 60:
            raise ValueError("invalid decision window")
        self.w.flags.writeable = False
        self.window = window

    def __call__(self, view):
        return decide(view, self.window, self.w)

    def save(self, path):
        data = dict(version=1, window=self.window,
                    weights=dict(zip(PARAMETERS, self.w.tolist(), strict=True)))
        with Path(path).open('x', encoding='utf-8', newline='\n') as f:
            json.dump(data, f, allow_nan=False, indent=2)

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_bytes())
        if (set(data) != {'version', 'window', 'weights'} or data['version'] != 1
                or set(data['weights']) != set(PARAMETERS)):
            raise ValueError("wrong search checkpoint")
        values = [data['weights'][key] for key in PARAMETERS]
        if any(type(x) not in (float, int) for x in values):
            raise ValueError("non-numeric parameter")
        return cls(values, data["window"])


def shared(case, k):
    """Read-only population axis. Each subsequent settlement produces fresh values."""
    state, tape, times = case
    n = len(state.alloy)
    def many(x):
        return np.broadcast_to(x, (k, n))
    menus = np.broadcast_to(tape.menus[:, None, :], (len(times), k, n))
    return (sim.State(*(many(x) for x in state)),
            sim.Tape(menus, *(many(x) for x in tape[1:])), times)


def evaluate_population(case, w, window):
    # [parameter, candidate, 1] broadcasts over episodes without materializing weights.
    params = w.T[:, :, None]
    return sim.play(shared(case, len(w)), lambda v: decide(v, window, params))[0]


def mix_cases(fresh, previous):
    """Replace a prefix with recoverable training misses, never the evaluation set."""
    if previous is None:
        return fresh, 0
    (s, tape, ts), ids = previous
    fs, ft, times = fresh
    if ts != times or len(ids) >= len(fs.alloy):
        raise ValueError("incompatible replay")

    def merge(a, b):
        return np.concatenate((a[..., ids], b[..., len(ids):]), axis=-1)
    return (sim.State(*map(merge, s, fs)), sim.Tape(*map(merge, tape, ft)), times), len(ids)


def train(config, seed, n=768, rounds=16, population=24, replay_fraction=0., *, outage_cost=0.):
    """Cross-entropy method. Fresh paired normal/stress tapes each generation."""
    if min(n, rounds) < 1 or population < 4 or not 0 <= replay_fraction < 1:
        raise ValueError("invalid training size")
    if type(outage_cost) not in (int, float) or not np.isfinite(outage_cost) or outage_cost < 0:
        raise ValueError("invalid price for an interruption")
    rng = np.random.default_rng(seed)
    window = int(config["gap"])
    mean = START.copy()
    std = SCALE.copy()
    history = []
    replay_rng = np.random.default_rng(np.random.SeedSequence([seed, 420]))
    previous = {False: None, True: None}
    replayed = 0
    for i in range(rounds):
        w = np.clip(mean+rng.normal(size=(population, len(mean)))*std, LOW, HIGH)
        w[0] = mean
        outcomes = []
        for hard in (False, True):
            case, used = mix_cases(sim.prepare(config, n, seed+i*7+int(hard), hard), previous[hard])
            replayed += used
            state = evaluate_population(case, w, window)
            # Same terminal test as the rules. The bounded soft term provides
            # feedback when none of the candidates reach all three targets.
            success = sim.score(state)
            reward = success + 0.06*sim.value(state)
            if outage_cost:
                reward -= outage_cost*(state.short > 0)
            if replay_fraction:
                # Each trajectory can be replayed once. Exclude carried-over columns.
                recoverable = used + np.flatnonzero(~success[0, used:] & success[1:, used:].any(axis=0))
                take = min(int(n*replay_fraction), len(recoverable))
                previous[hard] = ((case, replay_rng.choice(recoverable, take, replace=False))
                                  if take else None)
            outcomes.append(reward.mean(axis=1))
        fitness = np.mean(outcomes, axis=0)
        order = np.argsort(-fitness, kind='stable')
        elite = w[order[:population//4]]
        history.append(dict(generation=i, incumbent=float(fitness[0]),
                            best=float(fitness[order[0]])))
        mean = .25*mean + .75*elite.mean(axis=0)
        std = np.maximum(.03*SCALE, .5*std+.5*elite.std(axis=0))
    return Policy(mean, window), dict(generations=history, seed=seed, n=n,
                                     population=population, episodes=2*population*n*rounds,
                                     replayed=replayed, outage_cost=outage_cost)
