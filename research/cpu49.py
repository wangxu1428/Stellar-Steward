"""Small, interpretable four-action policy trained with NumPy only."""
from __future__ import annotations

import os
import numpy as np

from . import dynamic28 as d


_VERSION = 1
_FEATURES = 23
_ACTIONS = 4


class Policy:
    """Ridge linear action-value model. Calling it returns one action per row."""

    def __init__(self, weights):
        w = np.asarray(weights)
        if w.dtype.kind != "f":
            raise ValueError("Expected real floating-point policy weights")
        w = w.astype(np.float64, copy=False)
        if w.shape != (_FEATURES + 1, _ACTIONS) or not np.isfinite(w).all():
            raise ValueError("Invalid policy weights")
        self.weights = w.copy()
        self.weights.flags.writeable = False

    def __call__(self, view):
        x = np.asarray(d.features(view), dtype=np.float64)
        if x.ndim != 2 or x.shape[1] != _FEATURES or not np.isfinite(x).all():
            raise ValueError("Invalid feature matrix")
        q = np.concatenate((np.ones((len(x), 1)), x), axis=1) @ self.weights
        return np.argmax(q, axis=1).astype(np.int64)

    def save(self, path):
        """Write a portable archive without Python object serialization."""
        with open(os.fspath(path), "xb") as f:
            np.savez(f, version=np.array([_VERSION], dtype=np.int64), weights=self.weights)

    @classmethod
    def load(cls, path):
        with np.load(os.fspath(path), allow_pickle=False) as archive:
            if len(archive.files) != 2 or set(archive.files) != {"version", "weights"}:
                raise ValueError("Invalid policy archive")
            version = np.asarray(archive["version"])
            if version.shape != (1,) or version.dtype.kind not in "iu" or int(version[0]) != _VERSION:
                raise ValueError("Unsupported policy archive")
            return cls(archive["weights"])


def fit(case, seed):
    """Fit from only the trajectories contained in ``case``."""
    rng = np.random.default_rng(seed)
    final, history = d.play(case, d.balance, True)
    del final  # Outcome is not a feature or a training label.
    n = len(case[0].alloy)
    if n < 1:
        raise ValueError("Empty training split")
    ids = np.arange(n, dtype=np.intp)
    xx, yy = [], []
    for i, (view, _baseline_action) in enumerate(history):
        x = np.asarray(d.features(view), dtype=np.float64)
        # Keep action advantages and ties; remove the state-wide utility offset.
        y = np.asarray(d.counterfactual(case, history, i, ids), dtype=np.float64)
        if x.shape != (n, _FEATURES) or y.shape != (n, _ACTIONS) or not np.isfinite(x).all() or not np.isfinite(y).all():
            raise ValueError("Invalid training data")
        xx.append(x)
        yy.append(y - y.mean(axis=1, keepdims=True))
    if not xx:
        raise ValueError("Training case has no observations")
    x = np.concatenate(xx, axis=0)
    y = np.concatenate(yy, axis=0)
    order = rng.permutation(len(x))
    x, y = x[order], y[order]
    design = np.column_stack((np.ones(len(x)), x))
    penalty = np.eye(_FEATURES + 1, dtype=np.float64) * 0.05
    penalty[0, 0] = 0.0
    weights = np.linalg.solve(design.T @ design + penalty, design.T @ y)
    policy = Policy(weights)
    residual = design @ weights - y
    stats = {
        "seed": int(seed),
        "trajectories": int(n),
        "windows": int(len(history)),
        "samples": int(len(x)),
        "ridge": 0.05,
        "relative_rmse": float(np.sqrt(np.mean(residual ** 2))),
        "mean_action_spread": float(np.mean(np.max(y, axis=1) - np.min(y, axis=1))),
    }
    return policy, stats
