"""Train on counterfactual branches, select on validation only, seal before testing."""

import argparse
import copy
import hashlib
import json
import lzma
import time
from pathlib import Path

import torch

from .env60 import FEATURES, GOALS, Economy
from .intent60 import ACTIONS
from .metrics60 import paired
from .policy60 import Policy, choose, fit
from .split60 import partition


def demo():
    """Two unrelated, entirely synthetic groups for a zero-data smoke test."""
    from .test_industrial56 import sample

    def panel(offset, n):
        seats = []
        for i in range(n):
            e = sample(hive=i % 2 == 1)
            e["authority"] = "example_" + str(i % 4)
            e["stock"][1] += (offset + i) * 1000000
            seats.append(e)
        return {"empires": seats, "source": "synthetic_" + str(offset)}

    return {"main": panel(0, 8), "second": panel(20, 4)}


def opening(data):
    return partition(data)


def fingerprint(seats):
    return hashlib.sha256(
        json.dumps(seats, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def training_rows(seats, copies, seed):
    """Inventory and recurring-cost stresses applied only to training starts."""
    if type(copies) is not int or not 1 <= copies <= 256:
        raise ValueError("invalid augmentation")
    rng = torch.Generator().manual_seed(seed)
    rows = []
    for i in range(copies):
        for index, seat in enumerate(seats):
            e = copy.deepcopy(seat)
            if i:
                factors = torch.randint(35, 181, (8,), generator=rng).tolist()
                for k in (0, 1, 2, 3, 4, 6, 7):
                    if e["stock"][k] >= 0:
                        e["stock"][k] = e["stock"][k] * factors[k] // 100
                # Synthetic fixed expenses in an unscaled budget bucket.
                # No future frames, test identities or named empire exceptions.
                if i % 2:
                    resources = [j for j in (0, 1, 2, 3, 4, 7) if e["stock"][j] > 0]
                    if resources:
                        resource = resources[(index + i // 2) % len(resources)]
                        cost = max(0, e["net"][resource]) + max(1, e["stock"][resource] // 18)
                        e["cash"][1][14][resource] += cost
                        e["net"][resource] -= cost
            rows.append(e)
    return rows


def make(seats, months, interval, device):
    return Economy(
        [e for e in seats for _ in GOALS],
        list(GOALS) * len(seats),
        months=months,
        interval=interval,
        device=device,
    )


@torch.no_grad()
def collect(seats, months, interval, device, seed, model=None):
    env = make(seats, months, interval, device)
    rng = torch.Generator().manual_seed(seed)
    xs, qs = [], []
    while not env.done:
        x = env.observation()
        q = env.counterfactual(follow=1).float()
        xs.append(x)
        qs.append(q)
        # Policy iteration with a random component to cover missed states.
        a = torch.randint(len(ACTIONS), (env.n,), generator=rng).to(device)
        exploit = q.argmax(1) if model is None else choose(model, x)
        take = torch.rand(env.n, generator=rng).to(device) < 0.65
        env.step(torch.where(take, exploit, a))
    return torch.cat(xs), torch.cat(qs)


@torch.no_grad()
def evaluate(seats, months, interval, device, policies):
    """Compare all controllers from identical starts. One sample per empire."""
    env = make(seats * len(policies), months, interval, device)
    width = len(seats) * len(GOALS)
    start = env.value()
    counts = []
    while not env.done:
        obs = env.observation().split(width)
        actions = []
        for policy, features in zip(policies, obs, strict=True):
            if type(policy) is int:
                action = torch.full((width,), policy, device=device, dtype=torch.long)
            elif isinstance(policy, tuple):
                action = env.goals.new_tensor(policy).repeat(len(seats))
            else:
                action = choose(policy, features)
            actions.append(action)
        merged = torch.cat(actions)
        counts.append(merged)
        env.step(merged)
    shape = (len(policies), len(seats), len(GOALS))
    returns = (env.value() - start).view(shape).cpu()
    shortage = env.short_months.view(shape).cpu()
    series = torch.stack(counts).view(-1, *shape).cpu()
    return returns, shortage, series


def report(returns, shortage, actions, i):
    score = returns[i]
    mean = score.mean(1)
    return {
        "mean": mean.mean().item(),
        "seats": mean.tolist(),
        "goals": dict(zip(GOALS, score.mean(0).tolist())),
        "actions": torch.bincount(actions[:, i].flatten(), minlength=len(ACTIONS)).tolist(),
        "switches": int((actions[1:, i] != actions[:-1, i]).sum()),
        "shortage_months": shortage[i].double().mean().item(),
    }


def run(
    data,
    directory,
    *,
    device="cpu",
    months=120,
    interval=12,
    copies=4,
    seed=60,
    rounds=2,
    epochs=80,
):
    if not 1 <= rounds <= 8 or not 1 <= epochs <= 1000:
        raise ValueError("invalid training budget")
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=False)
    groups = opening(data)
    train = training_rows(groups["train"], copies, seed)
    valid = groups["validation"]
    settings = {
        "months": months,
        "interval": interval,
        "copies": copies,
        "seed": seed,
        "rounds": rounds,
        "epochs": epochs,
        "goals": GOALS,
        "actions": ACTIONS,
        "features": FEATURES,
        "torch": str(torch.__version__),
        "device": str(device),
    }
    history, xs, qs, models = [], [], [], []
    model = None
    start = time.perf_counter()
    for cycle in range(rounds):
        x, q = collect(train, months, interval, device, seed + cycle, model)
        xs.append(x)
        qs.append(q)
        model, stats = fit(torch.cat(xs), torch.cat(qs), seed=seed + cycle, epochs=epochs)
        model.eval()
        models.append(model)
        history.append(
            {
                "fit": stats,
                "states": len(x),
                "spread": float((q.amax(1) - q.amin(1)).mean()),
                "informative": int((q.amax(1) - q.amin(1) > 1e-5).sum()),
            }
        )
    elapsed = time.perf_counter() - start
    # No selection on the held-out history. Include every fixed strategy.
    static = list(range(len(ACTIONS)))
    vals, delays, acts = evaluate(valid, months, interval, device, static + models)
    best = int(vals[len(static) :].mean((1, 2)).argmax())
    fixed = int(vals[: len(static)].mean((1, 2)).argmax())
    by_goal = tuple(vals[: len(static)].mean(1).argmax(0).tolist())
    # Freeze both validation-selected references before exposing the test starts.
    selected = models[best]
    checkpoint = path / "policy.pt"
    torch.save({k: v.detach().cpu() for k, v in selected.state_dict().items()}, checkpoint)
    digest = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    evidence = {
        "settings": settings,
        "train_digest": fingerprint(groups["train"]),
        "validation_digest": fingerprint(valid),
        "checkpoint": digest,
        "train_seats": len(groups["train"]),
        "validation_seats": len(valid),
        "selection": best,
        "fixed": fixed,
        "by_goal": by_goal,
        "iterations": history,
        "validation": [report(vals, delays, acts, i) for i in range(len(vals))],
    }
    (path / "seal.json").write_text(json.dumps(evidence, allow_nan=False, indent=2))
    restored = Policy(FEATURES).to(device)
    restored.load_state_dict(torch.load(checkpoint, map_location=device, weights_only=True))
    restored.eval()
    test = groups["test"]
    result, lack, moves = evaluate(test, months, interval, device, [0, fixed, by_goal, restored])
    tests = [report(result, lack, moves, i) for i in range(4)]
    comparisons = [paired(t["seats"], tests[-1]["seats"], seed=seed) for t in tests[:-1]]
    # Never publishes weights into a mod. A positive result is still simulator-only.
    measured = {
        "test_digest": fingerprint(test),
        "test_seats": len(test),
        "rule": tests[0],
        "fixed": tests[1],
        "goal_rule": tests[2],
        "learned": tests[3],
        "vs_rule": comparisons[0],
        "vs_fixed": comparisons[1],
        "vs_goal_rule": comparisons[2],
        "training_seconds": elapsed,
        "states_per_second": sum(m["states"] for m in history) / elapsed,
    }
    (path / "result.json").write_text(json.dumps(measured, allow_nan=False, indent=2))
    return evidence, measured


def main():
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    p.add_argument("--openings", type=Path)
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    for k, default in {
        "months": 120,
        "interval": 12,
        "copies": 4,
        "seed": 60,
        "rounds": 2,
        "epochs": 80,
    }.items():
        p.add_argument("--" + k, type=int, default=default)
    args = vars(p.parse_args())
    source = args.pop("openings")
    data = json.loads(lzma.decompress(source.read_bytes())) if source else demo()
    args["directory"] = args.pop("output")
    _, result = run(data, **args)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
