"""Small, device-local technology draw for abstract galaxy studies."""

import torch


def draw(known, priority, weights, noise):
    """Weighted sampling without replacement, followed by preference selection.

    Inputs: bool [B,N,12], int64 [B,N], int64 [12], int64 [B,N,12].
    An offer does not grant its prerequisites. Missing cards are -1.
    """
    if known.ndim != 3 or known.shape[-1] != 12 or known.dtype != torch.bool:
        raise ValueError("known must be bool [B,N,12]")
    if priority.shape != known.shape[:2] or priority.dtype != torch.int64:
        raise ValueError("priority must be int64 [B,N]")
    if weights.shape != (12,) or weights.dtype != torch.int64:
        raise ValueError("weights must be int64 [12]")
    if noise.shape != known.shape or noise.dtype != torch.int64:
        raise ValueError("noise must be int64 [B,N,12]")
    if any(t.device != known.device for t in (priority, weights, noise)):
        raise ValueError("all tensors must share a device")
    ids = torch.arange(12, device=known.device, dtype=torch.int64)
    domains = ids.remainder(4)
    layers = ids.div(4, rounding_mode="floor")
    unlocked = (layers == 0) | torch.cat(
        (torch.zeros_like(known[..., :4]), known[..., :8]), -1
    )
    eligible = unlocked & ~known & (weights > 0)
    race = -torch.log1p(-noise.double() / 1000001) / weights.clamp_min(1)
    order = race.masked_fill(~eligible, torch.inf).argsort(dim=-1, stable=True)[..., :3]
    cards = order.masked_fill(~eligible.gather(-1, order), -1)
    wanted = (domains[order] == priority[..., None]) & (cards >= 0)
    choice = cards.gather(-1, wanted.long().argmax(-1, keepdim=True)).squeeze(-1)
    return cards, choice
