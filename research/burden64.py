"""Optional capacity stress test. Stress slopes are assumptions, not fitted game constants."""

import torch

from .arsenal64 import Calibrated
from .env60 import Economy
from .industrial56 import S, month


class Navy:
    def __init__(self, capacity, percent, slope):
        if (
            not all(
                x.dtype == torch.long and x.shape == capacity.shape
                for x in (capacity, percent, slope)
            )
            or capacity.ndim != 1
        ):
            raise ValueError("one integer parameter per empire")
        if (
            (capacity <= 0)
            | (capacity > 9999)
            | (percent < 0)
            | (percent > 300)
            | (slope < 0)
            | (slope > 200)
        ).any():
            raise ValueError("outside stress grid")
        self.cap = capacity
        self.order = percent
        self.slope = slope
        self.total = capacity.new_zeros((capacity.numel(), 8))
        self.over = capacity * 0

    def request(self, b, s, default):
        # Positive target replaces the policy ceiling, never the actual yard,
        # priority or payment checks. Count pending conventional orders.
        reserved = 5 * (s.ship_work == 1).sum(1)
        more = (b.naval + s.naval_gain + reserved + 5) * 100 <= self.cap * self.order
        return torch.where(self.order == 0, default, more)

    def extra(self, b, s, freeze):
        # Estimate the opening military part separately. Do not tax transports.
        base = s.stock * 0
        regular = s.ships + b.military
        if hasattr(s, "yard"):
            regular = regular - s.yard.special
            base += s.yard.bill
        price = regular * b.cost
        base[:, 0] += price * 1050
        base[:, 4] += price * 350
        base[:, 6] += price * 250
        excess = (b.naval + s.naval_gain - self.cap).clamp_min(0)
        rate = excess * self.slope * 100 // self.cap
        add = base * rate[:, None] // 10000
        return add * (~freeze)[:, None]


class Stress(Calibrated):
    """Keep normal ship orders. Stress upkeep against the planner's moving ceiling."""

    def __init__(self, g, *args):
        super().__init__(g, *args)
        b = g.e.b
        g.e.s.navy = Moving(50 * (1 + b.bonus), b.naval * 0, b.naval * 0 + 100)


class Moving(Navy):
    def extra(self, b, s, freeze):
        self.cap = (
            (35 + 30 * s.worlds + 25 * (s.bases + b.starbases) + s.outposts * 3)
            * (1 + b.bonus)
        ).clamp_max(9999)
        return super().extra(b, s, freeze)


@torch.inference_mode()
def early(seats, device="cuda"):
    if len(seats) != 16:
        raise ValueError("expected 16 independent opening observations")
    arms = [
        (0, 0),
        (0, 100),
        (100, 100),
        (150, 0),
        (150, 50),
        (150, 100),
        (150, 200),
        (200, 100),
    ]
    e = Economy(seats * len(arms), months=240, device=device)
    b, s, f = e.b, e.s, e.f
    target, slope = b.naval.new_tensor(arms).repeat_interleave(16, dim=0).T
    # Base capacity with difficulty adjustment, held fixed. No unobserved modifiers.
    s.navy = n = Navy(50 * (1 + b.bonus), target, slope)
    peak = b.naval.clone()
    shortage = peak * 0
    first = peak * 0
    gap = peak * 0
    high = peak * 0
    negative = peak * 0
    late = peak * 0
    err = peak.new_zeros(())
    for i in range(240):
        used = b.naval + s.naval_gain
        over = used > n.cap
        n.over += over
        first += ((first == 0) & over) * (i + 1)
        peak = peak.maximum(used)
        n.total += n.extra(b, s, f.upkeep)
        _, issues = month(b, s, f, strict=True)
        drawdown = (s.net[:, [0, 4, 6]] < 0).any(1)
        negative += drawdown & over
        if i >= 228:
            late += drawdown & over
        err = err.maximum(issues.max())
        shortage += (s.consecutive[:, :5] > 0).any(1).long()
        gap += (
            (s.consecutive[:, 0] > 0)
            | (s.consecutive[:, 4] > 0)
            | (s.consecutive[:, 6] > 0)
        ).long()
        high = high.maximum(s.consecutive[:, [0, 4, 6]].amax(1))
    if int(err):
        raise ValueError("invalid ledger")
    table = torch.stack(
        (
            torch.arange(16, device=device).repeat(len(arms)),
            b.bonus,
            target,
            slope,
            n.cap,
            peak,
            n.over,
            first,
            shortage,
            gap,
            high,
            s.finished,
            s.ships,
            s.picks,
            s.techs,
            s.size,
            *((n.total[:, i] // S) for i in (0, 4, 6)),
            s.stock[:, 0] // S,
            s.stock[:, 4] // S,
            negative,
            late,
        ),
        1,
    )
    return dict(
        fields="seat bonus target slope cap peak months_over first_over shortage gaps longest sites ships traditions techs size extra_energy extra_alloys extra_trade energy alloys negative_over negative_last_year".split(),
        rows=table.tolist(),
        errors=int(err),
    )
