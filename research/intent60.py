"""Intent observation and controls for the planning56 scenario model."""

import torch

ACTIONS = ("balanced", "reserve", "industry", "science", "fleet", "expand", "recover")
DIM = 68
S = 100000


def _scaled(value, n, device, scale):
    if value is None:
        return torch.zeros((n, 1), dtype=torch.float32, device=device)
    x = torch.as_tensor(value, device=device).to(torch.float32)
    if x.ndim == 0:
        x = x.expand(n)
    if x.shape[0] != n:
        raise ValueError("observation batch mismatch")
    x = x.reshape(n, -1)
    x = torch.nan_to_num(x, nan=0.0, posinf=10.0, neginf=-10.0)
    return (x / float(scale)).clamp(-10.0, 10.0)


def observe(b, s, horizon):
    """Return independent float32[N,DIM], clamped to [-10,10].

    Fixed feature order: opening/current stocks (8 each), net flow (8), valid
    resource mask (8), opening/current population (1 each), jobs (10), research
    (3), tech levels (3), site/ship queue clocks (1 each), five start/completion
    count pairs (10), pressure, stress, elapsed, remaining horizon, size, worlds.
    It reads opening values and present state only.
    """
    n, device = s.stock.shape[0], s.stock.device
    site_clock = getattr(s, "site_clock", None)
    ship_clock = getattr(s, "ship_clock", None)
    elapsed = getattr(s, "elapsed", 0)
    parts = [
        _scaled(getattr(b, "stock", None), n, device, S * 1000),
        _scaled(s.stock, n, device, S * 1000),
        _scaled(getattr(s, "net", getattr(b, "net", None)), n, device, S * 100),
        _scaled(getattr(b, "valid", None), n, device, 1),
        _scaled(getattr(b, "population", None), n, device, 1000),
        _scaled(getattr(s, "population", None), n, device, 1000),
        _scaled(getattr(s, "jobs", None), n, device, 1000),
        _scaled(getattr(s, "research", None), n, device, 2200 * S),
        _scaled(getattr(s, "tech_level", None), n, device, 100),
        _scaled(site_clock.sum(1) if site_clock is not None else None, n, device, 100),
        _scaled(ship_clock.sum(1) if ship_clock is not None else None, n, device, 100),
    ]
    for start, done in (
        ("surface_start", "finished"),
        ("fleet_start", "ships"),
        ("colony_start", "colonies"),
        ("support_start", "support"),
        ("claim_start", "outposts"),
    ):
        parts.extend(
            (
                _scaled(getattr(s, start, None), n, device, 100),
                _scaled(getattr(s, done, None), n, device, 100),
            )
        )
    parts.extend(
        (
            _scaled(getattr(b, "pressure", None), n, device, S * 100),
            _scaled(getattr(s, "stress", None), n, device, 12),
            _scaled(elapsed, n, device, 240),
        )
    )
    h = torch.as_tensor(horizon, dtype=torch.float32, device=device)
    t = torch.as_tensor(elapsed, dtype=torch.float32, device=device)
    if h.ndim == 0:
        h = h.expand(n)
    if t.ndim == 0:
        t = t.expand(n)
    parts.append(_scaled(h - t, n, device, 240))
    parts.extend(
        (
            _scaled(getattr(s, "size", None), n, device, 1000),
            _scaled(getattr(s, "worlds", None), n, device, 100),
        )
    )
    result = torch.cat(parts, dim=1).to(torch.float32).clamp(-10.0, 10.0)
    if result.shape[1] != DIM:
        raise RuntimeError("observation schema width mismatch")
    return result.clone()


def apply(b, s, f, actions):
    """Set policy intent before stepping, resetting from init each call."""
    n = s.shares.shape[0]
    if (
        not isinstance(actions, torch.Tensor)
        or actions.dtype != torch.int64
        or actions.device != s.shares.device
        or actions.shape != (n,)
        or bool(((actions < 0) | (actions >= len(ACTIONS))).any())
    ):
        raise ValueError("expected one valid action ID per row")

    # Exact planning56.init staffing targets, including hive adjustment.
    base = s.shares.new_tensor([92, 105, 100, 94, 78, 150, 49, 55])[None, :].expand(n, -1).clone()
    hive = getattr(b, "hive", torch.zeros(n, dtype=torch.bool, device=s.shares.device)).to(
        torch.bool
    )
    delta = s.shares.new_tensor([0, 50, 20, -94, 10, 35, 65, 22])[None, :]
    base += hive[:, None].to(base.dtype) * delta
    chosen = base.clone()
    enabled = s.enabled.to(torch.bool)

    # Role 6 produces unity, role 7 trade. Science is not a stored currency
    # and influence has no corresponding civilian job here. Neither can be
    # substituted. A deficit changes priorities only if the caller opts in.
    stock_lane = s.stock.new_tensor([0, 1, 2, 3, 4, 7, 7, 6])
    stock = s.stock.index_select(1, stock_lane)
    drain = (-s.net.index_select(1, stock_lane)).clamp_min(0)
    valid = b.valid.index_select(1, stock_lane) & enabled & (drain > 0)
    valid[:, 5] = False
    # The most urgent role has the shortest remaining runway.
    runway = (stock * 1000 // drain.clamp_min(1)).masked_fill(~valid, 10**17)
    time_left, weakest = runway.min(1)
    recovery = (actions == 6) & (time_left < 24000)

    # Transfer target share from enabled donor roles. Cumulative rounding
    # conserves the allocation even when only a few roles are available.
    # Payroll positions 4 and 5 produce alloys and research. Position 7 is trade.
    target = torch.where(actions == 2, 4, 5)
    target = torch.where(recovery, weakest, target)
    tilt = (actions == 2) | (actions == 3) | recovery
    receiver = torch.nn.functional.one_hot(target, 8).to(torch.bool) & enabled
    donors = enabled & ~receiver
    weights = base.clamp_min(0) * donors
    available = weights.sum(1)
    amount = torch.where(recovery, 180, 20).minimum(available)
    cumulative = weights.cumsum(1) * amount[:, None] // available[:, None].clamp_min(1)
    cuts = torch.cat((cumulative[:, :1], cumulative[:, 1:] - cumulative[:, :-1]), 1)
    can_tilt = tilt & receiver.any(1) & donors.any(1)
    chosen += receiver.to(chosen.dtype) * (amount * can_tilt)[:, None]
    chosen -= cuts * can_tilt[:, None]

    reserve = actions == 1
    fleet = actions == 4
    expand = actions == 5
    f.sites.copy_(reserve)
    f.fleet.copy_(reserve | expand)
    f.frontier.copy_(reserve | fleet)
    f.colonies.copy_(reserve | fleet)
    f.support.copy_(reserve)
    urgency = torch.where(fleet, 135, torch.where(expand, 120, torch.where(reserve, 75, 100)))
    s.shares.copy_(chosen)
    s.urgency.copy_(urgency.to(s.urgency.dtype))
    return s, f
