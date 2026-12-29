"""Paired per-opening reward evaluation with seeded bootstrap CI."""

import math
import random
import statistics


def _validated_rewards(values, name):
    if not isinstance(values, list) or not values:
        raise ValueError(f"{name} must be a non-empty list")
    checked = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} values must be finite int or float, excluding bool")
        try:
            finite = math.isfinite(value)
        except (OverflowError, TypeError, ValueError):
            finite = False
        if not finite:
            raise ValueError(f"{name} values must be finite int or float, excluding bool")
        checked.append(value)
    return checked


def _percentile(sorted_values, fraction):
    """Linear interpolation at the (n - 1) * fraction position."""
    position = (len(sorted_values) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[lower]
    weight = position - lower
    return sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight


def paired(base, trial, *, seed=60, draws=2000):
    """Compare opening-level rewards with a paired mean-delta bootstrap CI."""
    base_values = _validated_rewards(base, "base")
    trial_values = _validated_rewards(trial, "trial")
    if len(base_values) != len(trial_values):
        raise ValueError("base and trial must have equal lengths")
    if isinstance(draws, bool) or not isinstance(draws, int) or draws <= 0:
        raise ValueError("draws must be a positive integer")
    deltas = [after - before for before, after in zip(base_values, trial_values)]
    for delta in deltas:
        if isinstance(delta, float) and not math.isfinite(delta):
            raise ValueError("reward differences must be finite")
    mean_delta = math.fsum(deltas) / len(deltas)
    if not math.isfinite(mean_delta):
        raise ValueError("mean reward difference must be finite")
    rng = random.Random(seed)
    n = len(deltas)
    bootstrap_means = []
    for _ in range(draws):
        bootstrap_means.append(math.fsum(deltas[rng.randrange(n)] for _ in range(n)) / n)
    bootstrap_means.sort()
    ci95 = [_percentile(bootstrap_means, 0.025), _percentile(bootstrap_means, 0.975)]
    return {
        "n": n,
        "wins": sum(d > 0 for d in deltas),
        "ties": sum(d == 0 for d in deltas),
        "losses": sum(d < 0 for d in deltas),
        "mean_delta": mean_delta,
        "median_delta": statistics.median(deltas),
        "ci95": ci95,
        "worst_delta": min(deltas),
    }
