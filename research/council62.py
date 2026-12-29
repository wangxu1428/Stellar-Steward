"""Optional common advisory desk for every living empire in an offline league.

The four objectives follow planner10. Ascension represents strategic commitments,
not reproduced species traits. Costs, naval deployments and losses use the ledger.
"""

import torch
from torch.nn.functional import one_hot

from .industrial56 import S
from .league61 import decisions
from .paths61 import BEAST, GENESIS, NEMESIS
from .policy60 import choose
from .tactics61 import persona

OBJECTIVES = ("balanced", "research", "military", "traditions")
PATHS = ("pending", "biological", "cybernetic", "synthetic", "psionic")
SCENARIOS = ("ordinary", "early", "defense", "late_defense")
# Integer preference scores over the seven learned and two additional actions.
PRIOR = (
    (6, 2, 4, 4, 2, 5, 2, 1, 2),
    (3, 1, 3, 8, 1, 3, 2, 1, 3),
    (2, 1, 7, 3, 6, 1, 2, 2, 2),
    (3, 2, 2, 4, 1, 2, 2, 1, 8),
)


class Campaign:
    """All tensors live on the world device. No access to future crisis targets."""

    program_picks = 12

    def __init__(self, g, objective, style, preference, hive, arrival, assisted, model):
        if g.turn or g.arrival < g.turns or g.campaign is not None:
            raise ValueError("campaign owns the invasion clock from the initial step")
        if model is None and assisted.any():
            raise ValueError("assisted rows require an offline policy")
        self.objective, self.style = objective, style
        self.preference, self.hive = preference, hive
        self.arrival, self.assisted = arrival, assisted
        self.model = model
        self.bias = g.z.new_tensor(PRIOR)[objective]
        for name in (
            "path paid changes rebuilt consulted combat turns "
            "neural_calls previous cooldown"
        ).split():
            setattr(self, name, g.z.clone())
        self.counts = g.z.new_zeros((*g.z.shape, 9))
        self.phase = g.hazard.clone()
        self.broken = g.hazard.clone()
        self.rally = g.hazard.clone()
        self.start = g.hazard.clone()
        self.end = g.hazard.clone()
        g.campaign = self

    def prepare(self, g, live):
        s = g.e.s
        # The four programs compete for the existing unity stock. Only one can be funded.
        unity = g.view(s.stock)[:, :, 7]
        pref = self.preference
        eligible = ~self.hive | (pref == 1) | (pref == 2)
        ready = live & eligible & (self.path == 0) & (g.view(s.picks) >= self.program_picks)
        ready &= (unity >= 1000 * S) & (g.view(s.techs) >= 4)
        self.path = torch.where(ready, pref, self.path)
        bill = 1000 * S * ready
        unity -= bill
        self.paid += bill
        # Real jobs must still be available. Never mint output or population.
        before = s.shares.sum(1)
        role = g.z.new_tensor([0, 2, 4, 5, 6])[self.path].flatten()
        mask = one_hot(role, 8).bool() & s.enabled.bool()
        shift = ((self.path > 0) & live).flatten() & mask.any(1)
        released = (s.shares // 9) * shift[:, None]
        s.shares += mask.long() * released.sum(1, keepdim=True) - released
        g.error = g.error.maximum((before - s.shares.sum(1)).abs().max())
        g.error = g.error.maximum((self.paid - (self.path > 0) * 1000 * S).abs().max())

    def arrive(self, g, active):
        # Four sequential sterilization hubs and a final core, abstract fleet equivalents.
        trigger = active & (g.turn == self.arrival) & (g.scale > 0) & (self.phase == 0)
        self.phase += trigger.long()
        self.start += trigger.long() * (2200 + g.turn * 5)
        g.hazard = torch.where(trigger, 8000 * g.scale, g.hazard)

    def respond(self, g, hazard):
        hazard = hazard & (g.result == 0)
        down = hazard & (g.hazard == 0)
        self.broken += down.long()
        self.phase += down.long()
        following = down & (self.phase <= 5)
        next_hp = g.scale * torch.where(self.phase == 5, 16000, 8000)
        g.hazard = torch.where(following, next_hp, g.hazard)
        self.end += (down & (self.phase == 6)) * (2200 + (g.turn + 1) * 5)
        self.rally += hazard.long()

    def plan(self, g):
        """Apply identical advice code to all assisted seats. Policies retain their goals."""
        x = g.observe()
        live = x["alive"] & (x["ended"] == 0)[:, None]
        assisted = live & self.assisted[:, None]
        base = decisions(g, self.style, adaptive=True)
        plan, self.previous, self.cooldown = persona(
            x, self.style, g.turn, base, self.previous, self.cooldown
        )
        self.turns += live
        self.consulted += assisted
        self.rebuilt += (self.cooldown > 0) & live
        # Compute values for exactly the rows under advice, using only current inputs.
        ix = torch.where(assisted.flatten())[0]
        neural = g.z.flatten().clone()
        if ix.numel():
            neural[ix] = choose(self.model, x["economy"].flatten(0, 1)[ix])
        neural = neural.reshape_as(g.z)
        self.neural_calls += assisted
        stock = x["stock"]
        net = g.view(g.e.s.net)
        risk = (
            (stock[:, :, :5] + 12 * net[:, :, :5] < 0) & (stock[:, :, :5] >= 0)
        ).any(2)
        crisis = (x["crisis"] > 0)[:, None]
        hostile = x["war"].any(2)
        warning = (
            x["threat"][:, None, :]
            & ~torch.eye(g.n, device=g.z.device, dtype=torch.bool)
        ).any(2)
        at_risk = crisis | hostile | warning
        self.combat += live & at_risk
        score = self.bias.clone()
        score += 4 * one_hot(plan["industry"], 9) + 3 * one_hot(neural, 9)
        score[:, :, 6] += 12 * risk
        score[:, :, 4] += 9 * at_risk + 3 * (self.path == 2)
        score[:, :, 3] += 4 * (self.path == 3) + 3 * (x["route"] == GENESIS)
        score[:, :, 2] += 6 * ((stock[:, :, 4] < 500 * S) & at_risk)
        score[:, :, 5] += 5 * ((g.turn < 5) & (self.objective == 0))
        score[:, :, 8] += 4 * ((self.path == 0) & (g.turn < 8))
        score[:, :, 8] -= 7 * ((self.objective == 3) & (self.path > 0))
        score[:, :, 7] += 16 * ((x["route"] == BEAST) & (x["stage"] < 2))
        chosen = score.argmax(2)
        self.changes += assisted & (chosen != plan["industry"])
        plan["industry"] = torch.where(assisted, chosen, plan["industry"])
        self.counts += one_hot(plan["industry"], 9) * live[..., None]
        # Research responds to supply, military danger and current commitments.
        field = torch.where(self.objective == 3, 3, self.objective)
        field = torch.where(risk, 0, torch.where(at_risk, 2, field))
        plan["field"] = torch.where(assisted, field, plan["field"])
        # Voluntary defense. A defender may preserve reserves, enemies may exploit the war.
        defender = (x["route"] != NEMESIS) & ~x["threat"]
        rally = torch.where(self.objective == 2, 85, torch.where(risk, 35, 65))
        plan["commit"] = torch.where(
            assisted & crisis & defender, rally, plan["commit"]
        )
        plan["offer"] = torch.where(
            assisted & defender & (crisis | warning), 1, plan["offer"]
        )
        plan["target"] = torch.where(
            assisted & crisis & defender & ~hostile & ~warning, -1, plan["target"]
        )
        return plan
