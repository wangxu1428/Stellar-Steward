"""Offline rollout improvement with a retained incumbent. No game commands.

At each decision compare complete feasible suffixes in one batch. The old
suffix is branch zero. The comparison guarantee only holds for this deterministic
simulator, the fixed objective and the same subsequent transition function.
"""

import hashlib
import json
from pathlib import Path

import torch

from .env60 import FEATURES, GOALS
from .intent60 import ACTIONS
from .policy60 import Policy, choose


def restore(folder, device="cpu"):
    """Load only a trusted local training run with the matching action schema."""
    folder = Path(folder)
    receipt = json.loads((folder / "seal.json").read_bytes())
    path = folder / "policy.pt"
    config = receipt["settings"]
    if (
        config["features"] != FEATURES
        or config["actions"] != list(ACTIONS)
        or config["goals"] != list(GOALS)
        or receipt["checkpoint"] != hashlib.sha256(path.read_bytes()).hexdigest()
    ):
        raise ValueError("checkpoint or decision interface mismatch")
    with torch.random.fork_rng(devices=[]):
        model = Policy(FEATURES)
    model.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return model.eval().to(device)


@torch.no_grad()
def review(env, model, incumbent=None):
    """Return a plan, alternatives and physical outcomes without advancing env."""
    count = (env.months - env.s.elapsed + env.interval - 1) // env.interval
    if count <= 0:
        raise RuntimeError("finished")
    if incumbent is None:
        incumbent = env.goals.new_zeros((env.n, count))
    if (
        not torch.is_tensor(incumbent)
        or incumbent.dtype != torch.long
        or incumbent.shape != (env.n, count)
        or incumbent.device != env.goals.device
        or ((incumbent < 0) | (incumbent >= len(ACTIONS))).any()
    ):
        raise ValueError("bad plan")
    # Keep old suffix, six constant plans, full neural policy, and six
    # one-decision deviations from the old plan. Never read a future snapshot.
    k = len(ACTIONS)
    width = 2 * k + 2
    fork = env.fork(width)
    device = env.goals.device
    fixed = torch.arange(k, device=device).expand(env.n, -1)
    plan = []
    prediction = []
    rows = torch.arange(env.n, device=device)
    start = env.value()
    for t in range(count):
        obs = fork.observation().view(env.n, width, -1)
        neural = choose(model, obs[:, k + 1])
        old = incumbent[:, t : t + 1]
        deviations = fixed if t == 0 else old.expand_as(fixed)
        a = torch.cat((old, fixed, neural[:, None], deviations), 1)
        plan.append(a)
        fork.step(a.flatten())
        prediction.append(fork.value().view(env.n, width) - start[:, None])
    plans = torch.stack(plan, 2)
    values = torch.stack(prediction, 2)
    final = values[:, :, -1]
    chosen = final.argmax(1)
    proposed = plans[rows, chosen]
    # Report the strongest tested continuation for each first move.
    by_action = final[:, None, :].masked_fill(plans[:, None, :, 0] != fixed[:, :, None], -torch.inf)
    best, idx = by_action.max(2)
    first = values[:, :, 0].gather(1, idx)
    short = (fork.short_months.view(env.n, width) - env.short_months[:, None]).gather(1, idx)
    return {
        "plan": proposed,
        "returns": best,
        "first_period": first,
        "shortage_months": short,
        "baseline": final[:, 1],
        "incumbent": final[:, 0],
        "learned": final[:, k + 1],
        "best_fixed": final[:, 1 : k + 1].amax(1),
        "selected": final[rows, chosen],
        "policy_branch": chosen,
    }


@torch.no_grad()
def replay(env, model):
    """Roll forward in simulation only. Retain the previously chosen tail."""
    old = None
    log = []
    start = env.value()
    while not env.done:
        r = review(env, model, old)
        if log:
            torch.testing.assert_close(env.value() - start + r["incumbent"], log[-1]["projected"])
        new = r["plan"][:, 0]
        r["projected"] = env.value() - start + r["selected"]
        if (r["selected"] < r["incumbent"]).any():
            raise ArithmeticError("discarded better continuation")
        log.append(r)
        env.step(new)
        old = r["plan"][:, 1:]
    if not log:
        raise ValueError("empty replay")
    total = env.value() - start
    torch.testing.assert_close(total, log[-1]["projected"])
    return total, log
