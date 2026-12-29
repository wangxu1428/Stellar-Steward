"""Batched, headless, finite-horizon stewardship decisions on the industrial ledger.

No file reader, game process, future labels or fitted model is needed here.
Actions are priorities. Admission and payment are still decided by the ledger.
"""

from types import SimpleNamespace

import torch
from torch.nn.functional import one_hot

from .industrial56 import month, split
from .intent60 import ACTIONS, DIM, apply, observe
from .planning56 import init
from .production56 import S, inputs

GOALS = ("development", "research", "security")
FEATURES = DIM + len(GOALS)


# These singleton axes index roles, lots or lanes, even in a one-empire episode.
_TABLES = frozenset(
    [
        "lanes",
        "goods",
        "lots",
        "reserve",
        "candidates",
        "roles",
        "units",
        "costs",
        "days",
        "maintenance",
        "inventory",
    ]
)


def _copy(ns, copies, size):
    def duplicate(k, v):
        if not torch.is_tensor(v):
            return v
        if k not in _TABLES and v.ndim and v.shape[0] == size and copies != 1:
            return v.repeat_interleave(copies, dim=0)
        return v.clone()

    return SimpleNamespace(**{k: duplicate(k, v) for k, v in vars(ns).items()})


class Economy:
    """One vector row per independent empire. A reset constructs a fresh Economy."""

    def __init__(self, seats, goals=None, *, months=120, interval=12, device="cpu"):
        if type(months) is not int or not 1 <= months <= 240:
            raise ValueError("horizon must be 1..240 months")
        if type(interval) is not int or not 1 <= interval <= months:
            raise ValueError("invalid decision interval")
        self.b = inputs(seats, device)
        self.n = len(seats)
        self.s, self.f = init(self.b, ["full"] * self.n)
        self.months, self.interval = months, interval
        if goals is None:
            goals = [GOALS[0]] * self.n
        if len(goals) != self.n or any(v not in GOALS for v in goals):
            raise ValueError("one known strategic goal per seat")
        self.goals = self.b.stock.new_tensor([GOALS.index(v) for v in goals])
        self.loss = self.goals.double().zero_()
        self.short_months = torch.zeros_like(self.goals)
        self.failed = False

    @property
    def done(self):
        return self.s.elapsed >= self.months

    def observation(self):
        if self.failed:
            raise RuntimeError("discard failed ledger")
        return torch.cat(
            (observe(self.b, self.s, self.months), one_hot(self.goals, len(GOALS)).float()), 1
        )

    def fork(self, copies=1):
        """Independent rows ordered as each original followed by its siblings."""
        if self.failed or type(copies) is not int or copies < 1 or copies > 64:
            raise ValueError("invalid fork")
        other = object.__new__(type(self))
        other.n = self.n * copies
        other.interval, other.months = self.interval, self.months
        other.failed = False
        for name in ("goals", "loss", "short_months"):
            setattr(other, name, getattr(self, name).repeat_interleave(copies))
        for name in ("b", "s", "f"):
            setattr(other, name, _copy(getattr(self, name), copies, self.n))
        return other

    def components(self):
        """Scenario utilities in three dimensions. No credit for issuing an order."""
        s = self.s
        liquid = (s.stock[:, :5].double() / (500 * S)).clamp(0, 1)
        reserve = (liquid * self.b.valid[:, :5]).sum(1)
        development = (
            4 * s.colonies
            + s.network
            + 0.4 * s.outposts
            + 0.3 * s.finished
            + 0.4 * (s.picks - self.b.traditions)
            + reserve
        )
        # Research progress is valued below completion even at a cost change.
        price = (
            (2200 + 550 * s.tech_level) * (1000 + 2 * (s.size[:, None] - 100).clamp_min(0)) * 100
        )
        science = s.techs + (s.research.double() / price).clamp(0, 1).sum(1)
        security = s.ships.double() + 0.5 * s.bases
        return torch.stack((development, science, security), 1)

    def value(self):
        v = self.components()
        return v.sum(1) * 0.20 + v.gather(1, self.goals[:, None]).squeeze(1) * 0.80 - self.loss

    @torch.no_grad()
    def step(self, actions, *, trace=False):
        """Return observation, delta utility, shared horizon flag and diagnostics."""
        if self.done or self.failed:
            raise RuntimeError("episode closed")
        if (
            not torch.is_tensor(actions)
            or actions.dtype != torch.long
            or actions.shape != (self.n,)
            or actions.device != self.goals.device
            or ((actions < 0) | (actions >= len(ACTIONS))).any()
        ):
            raise ValueError("invalid batch of actions")
        before = self.value()
        self.failed = True
        apply(self.b, self.s, self.f, actions)
        errors = []
        history = []
        missing = []
        for _ in range(min(self.interval, self.months - self.s.elapsed)):
            row, err = month(self.b, self.s, self.f, strict=True)
            errors.append(err)
            missing.append(split(row)["unmet"])
            if trace:
                history.append(row)
        bad = torch.stack(errors)
        if bad.any():
            raise ArithmeticError(
                "month in step, row, invariant: " + str(bad.nonzero()[0].tolist())
            )
        lack = torch.stack(missing)
        months = (lack > 0).any(2).sum(0)
        self.short_months += months
        self.loss += months * 0.15 + lack.double().sum((0, 2)) / (100 * S)
        reward = self.value() - before
        if not torch.isfinite(reward).all():
            raise ArithmeticError("nonfinite return")
        self.failed = False
        info = {
            "month": self.s.elapsed,
            "shortage_months": months,
            "unmet": lack.sum(0),
            "components": self.components(),
        }
        if trace:
            info["ledger"] = torch.stack(history)
        return self.observation(), reward, self.done, info

    def counterfactual(self, *, follow=1):
        """Compare all current orders, then the same neutral continuation."""
        if type(follow) is not int or not 0 <= follow <= 20:
            raise ValueError("invalid rollout depth")
        width = len(ACTIONS)
        branch = self.fork(width)
        actions = torch.arange(width, device=self.goals.device).repeat(self.n)
        _, score, end, _ = branch.step(actions)
        for _ in range(follow):
            if end:
                break
            _, extra, end, _ = branch.step(torch.zeros_like(actions))
            score += extra
        return score.reshape(self.n, width)
