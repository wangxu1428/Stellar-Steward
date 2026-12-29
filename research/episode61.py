"""Replayable full-information transitions for offline research. No game or network IO."""

import hashlib

import torch

from .world61 import FIELDS


def stream(env, actor):
    """Yield immutable-by-copy observations, orders, outcome and terminal mask.

    Do not train on inactive padding. Each surviving seat in the terminal transition
    gets the result. For earlier eliminations use the eliminated mask as a loss.
    """
    while env.turn < env.turns and (env.result == 0).any():
        current = env.observe()
        valid = current["alive"] & (current["ended"] == 0)[:, None]
        orders = actor({k: v.clone() for k, v in current.items()})
        payoff, result = env.step(orders)
        eliminated = valid & ~env.alive
        terminal = eliminated | (result != 0)[:, None]
        reward = torch.where(eliminated, -1.0, payoff) * valid
        yield dict(
            turn=env.turn - 1,
            state=current,
            actions={k: orders[k].clone() for k in FIELDS},
            valid=valid,
            reward=reward,
            terminal=terminal,
            ending=result,
            truncated=(result == 4)[:, None] & valid & ~eliminated,
            next_state=env.observe(),
        )


def fingerprint(rows):
    """Digest discrete trajectories only. Float policy inputs are device-specific."""
    h = hashlib.sha256()
    for item in rows:
        for group in ("state", "actions", "next_state"):
            for k, v in sorted(item[group].items()):
                if not v.is_floating_point():
                    h.update(str((group, k, tuple(v.shape))).encode())
                    h.update(v.cpu().contiguous().numpy().tobytes())
        for k in ("reward", "valid", "terminal", "ending", "truncated"):
            h.update(item[k].cpu().contiguous().numpy().tobytes())
    return h.hexdigest()
