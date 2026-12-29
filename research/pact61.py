"""Vectorized treaty rules for independent abstract research.

Trust threshold: 60. Mutual offers add 10 trust per round, or 20 during a
global crisis. Hostility subtracts 30. A pact requires living parties,
mutual offers, no hostility, and threshold trust. Withdrawal or hostility
breaks an existing pact; that breach round is the one round of attack cooldown.
"""

import torch


def treaties(alive, offer, hostile, trust, pact, threat):
    """Return updated symmetric trust, symmetric pacts, and attack permissions."""
    if alive.ndim != 2 or alive.dtype != torch.bool:
        raise ValueError("alive must be bool [B,N]")
    b, n = alive.shape
    if n < 3:
        raise ValueError("N must be at least 3")
    if offer.shape != (b, n, n) or offer.dtype != torch.bool:
        raise ValueError("offer must be bool [B,N,N]")
    if hostile.shape != (b, n, n) or hostile.dtype != torch.bool:
        raise ValueError("hostile must be bool [B,N,N]")
    if pact.shape != (b, n, n) or pact.dtype != torch.bool:
        raise ValueError("pact must be bool [B,N,N]")
    if trust.shape != (b, n, n) or trust.dtype != torch.int64:
        raise ValueError("trust must be int64 [B,N,N]")
    if threat.shape != (b,) or threat.dtype != torch.bool:
        raise ValueError("threat must be bool [B]")
    if any(x.device != alive.device for x in (offer, hostile, trust, pact, threat)):
        raise ValueError("all tensors must be on the same device")

    live_pair = alive.unsqueeze(2) & alive.unsqueeze(1)
    eye = torch.eye(n, dtype=torch.bool, device=alive.device).unsqueeze(0)
    pair = live_pair & ~eye
    mutual_offer = offer & offer.transpose(1, 2) & pair
    hostility = hostile | hostile.transpose(1, 2)
    active_trust = (trust + trust.transpose(1, 2)) // 2
    rate = torch.where(threat[:, None, None], 20, 10)
    delta = mutual_offer.to(torch.int64) * rate - hostility.to(torch.int64) * 30
    new_trust = (active_trust + delta).clamp(-100, 100)
    new_trust = torch.where(pair, new_trust, torch.zeros_like(new_trust))

    old_pact = pact & pact.transpose(1, 2) & pair
    breach = old_pact & (~mutual_offer | hostility)
    keep_pact = old_pact & ~breach
    form_pact = mutual_offer & ~hostility & (new_trust >= 60)
    new_pact = (keep_pact | form_pact) & pair
    cooling = breach
    can_attack = pair & ~new_pact & ~cooling
    return new_trust, new_pact, can_attack
