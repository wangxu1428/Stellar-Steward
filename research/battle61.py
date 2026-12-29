"""Small, simultaneous tensor model for abstract multi-empire battles.

Inputs are int64 fleet/power/land tensors and bool attacks/pact tensors on one
device. Values must satisfy the contracts documented by fight; invalid attack
edges (dead, self, or allied targets) are ignored without changing inputs.
"""

import torch


def fight(fleet, power, land, attacks, pact):
    """Return (ship losses, land delta), each int64 [B,N], without mutation.

    One attacking edge per empire and symmetric pact are input preconditions.
    Each empire splits its fleet evenly between attack and reserve when it is
    both attacking and under attack; otherwise its attacking fleet is whole.
    Pact reserve may support one incoming allied target (lowest index), while
    self defense takes priority. Combat is simultaneous. A winning coalition
    transfers one system, credited to its strongest attacker (lowest-index tie).
    """
    if fleet.ndim != 2 or power.shape != fleet.shape or land.shape != fleet.shape:
        raise ValueError("fleet, power, and land must share shape [B,N]")
    b, n = fleet.shape
    if n < 3:
        raise ValueError("N must be at least 3")
    if attacks.shape != (b, n, n) or pact.shape != (b, n, n):
        raise ValueError("attacks and pact must have shape [B,N,N]")
    if (
        fleet.dtype != torch.int64
        or power.dtype != torch.int64
        or land.dtype != torch.int64
    ):
        raise TypeError("fleet, power, and land must be int64")
    if attacks.dtype != torch.bool or pact.dtype != torch.bool:
        raise TypeError("attacks and pact must be bool")
    if not (
        fleet.device == power.device == land.device == attacks.device == pact.device
    ):
        raise ValueError("all tensors must be on the same device")

    idx = torch.arange(n, device=fleet.device)
    no_self = idx[:, None] != idx[None, :]
    alive = land > 0
    valid = attacks & no_self & ~pact & alive.unsqueeze(1) & alive.unsqueeze(2)
    valid &= valid.long().cumsum(2) == 1
    fleet = fleet * alive
    incoming = valid.any(dim=1)
    has_attack = valid.any(dim=2)
    committed = torch.where(incoming & has_attack, fleet // 2, fleet) * has_attack
    reserve = fleet - committed
    attack_units = committed * has_attack.to(torch.int64)
    attack_power_edges = valid.to(torch.int64) * (attack_units * power).unsqueeze(2)
    incoming_power = attack_power_edges.sum(dim=1)

    candidates = pact & incoming.unsqueeze(1) & ~incoming.unsqueeze(2)
    first_target = candidates.to(torch.int64).argmax(dim=2)
    target_ids = idx.view(1, 1, n)
    support = candidates & (target_ids == first_target.unsqueeze(2))
    own_defense = reserve * power
    defense_power = own_defense + (
        support.to(torch.int64) * own_defense.unsqueeze(2)
    ).sum(dim=1)

    denom = (incoming_power + defense_power).clamp_min(1)
    attack_losses = (
        attack_units.unsqueeze(2) * defense_power.unsqueeze(1) + denom.unsqueeze(1) - 1
    ) // denom.unsqueeze(1)
    attack_losses = (attack_losses * valid.to(torch.int64)).sum(dim=2)

    own_loss = (reserve * incoming_power + denom - 1) // denom
    own_loss = torch.minimum(own_loss, reserve)
    support_loss = (
        reserve.unsqueeze(2) * incoming_power.unsqueeze(1) + denom.unsqueeze(1) - 1
    ) // denom.unsqueeze(1)
    support_loss = torch.minimum(support_loss, reserve.unsqueeze(2))
    ally_loss = (support.to(torch.int64) * support_loss).sum(dim=2)
    losses = torch.minimum(attack_losses + own_loss + ally_loss, fleet)

    captured = (incoming_power > defense_power) & (land > 0)
    winner = attack_power_edges.argmax(dim=1)
    credit = torch.nn.functional.one_hot(winner, num_classes=n).to(torch.int64)
    gained = (credit * captured.unsqueeze(2).to(torch.int64)).sum(dim=1)
    delta = gained - captured.to(torch.int64)
    return losses, delta
