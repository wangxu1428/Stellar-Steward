"""Four economic and diplomatic hypotheses, not reconstructions of specific people."""

import torch

from .industrial56 import S
from .policy60 import choose

TYPES = ("diplomat", "commander", "fortress", "raider")


def persona(x, kind, turn, fallback, previous, cooldown):
    """Replace decisions using current observations and private casualty memory."""
    n = kind.size(1)
    fleet = x["fleet"]
    danger = x["war"].any(2) | (x["crisis"][:, None] > 0)
    active = x["alive"] & (x["ended"] == 0)[:, None]
    regroup = (previous >= 3) & (fleet * 2 < previous)
    cooldown = torch.where(regroup, 3, cooldown)
    rebuilding = cooldown > 0
    debt = ((x["stock"][..., [2, 3, 4]] < S) & (x["stock"][..., [2, 3, 4]] >= 0)).any(2)
    legal = (
        x["alive"][:, None, :]
        & ~x["pact"]
        & ~torch.eye(n, dtype=torch.bool, device=kind.device)
    )
    weak = fleet[:, None, :] < fleet[:, :, None]
    isolated = ~x["pact"].any(2)[:, None, :]
    distracted = x["war"].any(2)[:, None, :]
    commander = ((kind == 1) & (turn >= 10))[:, :, None] & weak & isolated
    raider = ((kind == 3) & (fleet >= 3) & ~rebuilding)[:, :, None] & distracted & weak
    choices = legal & (commander | raider)
    cost = (fleet + x["land"])[:, None, :].expand_as(choices)
    victim = cost.masked_fill(~choices, 10**9).argmin(2)
    strike = torch.where(choices.any(2), victim, -1)
    target = torch.where(
        (x["threat"][:, None, :] & legal).any(2), fallback["target"], strike
    )
    target = torch.where(rebuilding, -1, target)
    focus = torch.full_like(kind, 8 if turn < 4 else 3)
    focus = torch.where((kind == 0) & (turn < 2), 5, focus)
    focus = torch.where((kind == 1) & (turn >= 4), 2 if turn < 8 else 4, focus)
    focus = torch.where(
        kind == 2, torch.where(debt, 6, torch.where(danger, 4, 3)), focus
    )
    focus = torch.where((kind == 3) & (turn >= 3), torch.where(rebuilding, 2, 4), focus)
    focus = torch.where(((kind == 0) & danger) | (target >= 0), 4, focus)
    # A policy may pursue a special endgame but receives no free resources.
    focus = torch.where((x["route"] == 3) & (x["stage"] < 2) & ~danger, 7, focus)
    order = dict(
        fallback,
        industry=focus,
        target=target,
        offer=((kind == 0) | (kind == 2)).long(),
        field=torch.where(kind == 0, 3, torch.where(kind == 2, 1, 2)),
        hunt=((x["route"] == 3) & ~rebuilding).long(),
        commit=torch.where(rebuilding, 10, torch.where(kind == 2, 75, 50)),
    )
    return order, torch.where(active, fleet, previous), (cooldown - 1).clamp_min(0)


def intervene(orders, observation, controller, model):
    if model is None:
        raise ValueError("a frozen checkpoint is required")
    action = choose(model, observation["economy"].flatten(0, 1)).reshape_as(controller)
    override = (controller == 1) | ((controller == 2) & (orders["industry"] < 7))
    return dict(orders, industry=torch.where(override, action, orders["industry"]))
