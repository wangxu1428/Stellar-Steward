"""Deterministic relative-value policy."""

from __future__ import annotations

import math

import torch
from torch import nn

from .intent60 import ACTIONS


class Policy(nn.Module):
    """Map [N,D] observations to one score per action."""

    def __init__(self, dim: int, hidden: int = 48) -> None:
        super().__init__()
        if dim <= 0 or hidden <= 0:
            raise ValueError("dim and hidden must be positive")
        self.dim = int(dim)
        self.net = nn.Sequential(nn.Linear(dim, hidden), nn.Tanh(), nn.Linear(hidden, len(ACTIONS)))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if x.ndim != 2 or x.shape[1] != self.dim:
            raise ValueError(f"x must have shape [N, {self.dim}]")
        return self.net(x)


def _validate(x, q=None):
    if (
        not isinstance(x, torch.Tensor)
        or x.dtype != torch.float32
        or x.ndim != 2
        or not x.shape[0]
        or not x.shape[1]
    ):
        raise ValueError("x must be nonempty rank-2 float32")
    if not bool(torch.isfinite(x).all().item()):
        raise ValueError("x must be finite")
    if q is not None:
        if (
            not isinstance(q, torch.Tensor)
            or q.dtype != torch.float32
            or q.ndim != 2
            or tuple(q.shape) != (x.shape[0], len(ACTIONS))
        ):
            raise ValueError("expected one float32 value per row and action")
        if q.device != x.device:
            raise ValueError("x and q must share a device")
        if not bool(torch.isfinite(q).all().item()):
            raise ValueError("q must be finite")


def fit(
    x: torch.Tensor, q: torch.Tensor, *, seed: int = 123, epochs: int = 80
) -> tuple[Policy, dict[str, float]]:
    """Fit centered, balanced candidate values without changing inputs or caller RNG."""
    _validate(x, q)
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("seed must be an integer")
    if not isinstance(epochs, int) or isinstance(epochs, bool) or epochs <= 0:
        raise ValueError("epochs must be positive")
    centered = q - q.mean(dim=1, keepdim=True)
    scale = centered.abs().median(dim=1, keepdim=True).values
    target = (centered / scale.clamp_min(0.05)).clamp(-4, 4).detach()
    devices = (
        [x.device.index if x.device.index is not None else torch.cuda.current_device()]
        if x.device.type == "cuda"
        else []
    )
    with torch.random.fork_rng(devices=devices):
        torch.random.default_generator.manual_seed(seed)
        model = Policy(x.shape[1]).to(device=x.device, dtype=torch.float32)
        if not target.any():
            with torch.no_grad():
                model.net[-1].weight.zero_()
                model.net[-1].bias.zero_()
            return model.eval(), {"loss_before": 0.0, "loss_after": 0.0}
        optimizer = torch.optim.Adam(model.parameters(), lr=0.01)
        batch = min(512, x.shape[0])
        generator = torch.Generator(device=x.device)
        generator.manual_seed(seed)

        def loss_value():
            y = model(x)
            y = y - y.mean(dim=1, keepdim=True)
            return ((y - target) ** 2).mean()

        with torch.no_grad():
            before = float(loss_value().item())
        model.train()
        for _ in range(epochs):
            order = torch.randperm(x.shape[0], generator=generator, device=x.device)
            for ids in order.split(batch):
                optimizer.zero_grad(set_to_none=True)
                y = model(x.index_select(0, ids))
                y = y - y.mean(dim=1, keepdim=True)
                loss = ((y - target.index_select(0, ids)) ** 2).mean()
                loss.backward()
                optimizer.step()
        model.eval()
        with torch.no_grad():
            after = float(loss_value().item())
    return model, {"loss_before": before, "loss_after": after}


def choose(model: Policy, x: torch.Tensor, margin: float = 0.0) -> torch.Tensor:
    """Greedily choose a positive relative score; otherwise prefer action zero."""
    _validate(x)
    if not isinstance(model, Policy):
        raise ValueError("model must be Policy")
    param = next(model.parameters())
    if x.device != param.device or x.dtype != param.dtype:
        raise ValueError("x and model device/dtype must match")
    if (
        not isinstance(margin, (int, float))
        or isinstance(margin, bool)
        or not math.isfinite(float(margin))
        or margin < 0
    ):
        raise ValueError("margin must be finite and nonnegative")
    with torch.no_grad():
        y = model(x)
        y = y - y[:, :1]
        best, action = y.max(dim=1)
        return torch.where(best > float(margin), action, torch.zeros_like(action)).to(
            device=x.device, dtype=torch.long
        )
