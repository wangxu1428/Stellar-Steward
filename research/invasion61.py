from __future__ import annotations


def invade(hp, fleet, power, land, commit, target, growth):
    "One external crisis turn; all arguments are same-device int64 tensors."
    import torch

    xs = (hp, fleet, power, land, commit, target, growth)
    if any(not isinstance(x, torch.Tensor) for x in xs):
        raise TypeError("inputs must be torch tensors")
    if any(x.dtype != torch.int64 for x in xs):
        raise TypeError("inputs must be int64")
    if any(x.device != hp.device for x in xs):
        raise ValueError("inputs must share a device")
    if (
        hp.ndim != 1
        or fleet.ndim != 2
        or power.shape != fleet.shape
        or land.shape != fleet.shape
        or commit.shape != fleet.shape
    ):
        raise ValueError("expected hp [B], other matrix inputs [B,N]")
    b, n = fleet.shape
    if n < 3 or hp.shape != (b,) or target.shape != (b,) or growth.shape != (b,):
        raise ValueError("matching B and N >= 3 required")
    alive = land > 0
    first = alive.to(torch.int64).argmax(dim=1)
    requested = alive.gather(1, target[:, None]).squeeze(1)
    chosen = torch.where(requested, target, first)
    chosen = torch.where(alive.any(dim=1), chosen, target)
    active = hp > 0
    ships = torch.where(alive & active[:, None], fleet * commit // 100, 0)
    sent = ships * power
    total = sent.sum(dim=1)
    success = active & (total >= hp)
    used = torch.minimum(hp, total)
    denom = total.clamp(min=1)
    contribution = torch.where(
        active[:, None], sent * used[:, None] // denom[:, None], 0
    )
    residue = torch.where(active, used - contribution.sum(dim=1), 0)
    first_sent = (sent > 0).to(torch.int64).argmax(dim=1)
    contribution = (
        contribution
        + torch.nn.functional.one_hot(first_sent, n).to(torch.int64) * residue[:, None]
    )
    loss = torch.where(
        success[:, None],
        (ships * used[:, None] + denom[:, None] - 1) // denom[:, None],
        ships,
    )
    loss = torch.minimum(loss, fleet)
    loss = torch.where(active[:, None], loss, 0)
    remaining = torch.where(active, (hp - total).clamp(min=0), 0)
    hp_new = torch.where(remaining > 0, remaining + growth, remaining)
    destroyed = torch.nn.functional.one_hot(chosen, n).to(torch.int64) * (
        active & ~success & alive.any(dim=1)
    )[:, None].to(torch.int64)
    return hp_new, loss, destroyed, contribution
