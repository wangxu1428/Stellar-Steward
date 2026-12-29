"""Batched independent uniform-price exchange."""

import torch


def _alloc(q, total, target):
    d = total.clamp_min(1)
    prod = q * target[:, None]
    base = torch.div(prod, d[:, None], rounding_mode="floor")
    rem = prod % d[:, None]
    left = target - base.sum(1)
    order = torch.argsort(rem, dim=1, descending=True, stable=True)
    rank = torch.argsort(order, dim=1, stable=True)
    return base + (rank < left[:, None]).to(torch.int64)


def clear(cash, stock, bid, ask, cap_cash, cap_stock, price, fee):
    """Clear [B,N] nonnegative int64 accounts (N>=3), price [B] in 1..1000.
    Capacities limit holdings; buyer pays price+ceil(price*fee/100), seller gets price.
    Value ranges are caller preconditions; no host reads or input mutation.
    """
    xs = (cash, stock, bid, ask, cap_cash, cap_stock, price)
    if any(not isinstance(x, torch.Tensor) for x in xs):
        raise TypeError("tensor inputs required")
    if cash.ndim != 2 or cash.shape[1] < 3:
        raise ValueError("expected [B,N], N>=3")
    if any(x.shape != cash.shape for x in xs[:-1]) or price.shape != (cash.shape[0],):
        raise ValueError("shape mismatch")
    if any(x.dtype != torch.int64 for x in xs):
        raise TypeError("int64 tensors required")
    if any(x.device != cash.device for x in xs):
        raise ValueError("device mismatch")
    if not isinstance(fee, int) or isinstance(fee, bool) or not 0 <= fee <= 50:
        raise ValueError("fee out of range")
    uf = torch.div(price * fee + 99, 100, rounding_mode="floor")
    unit = price + uf
    bq = torch.minimum(
        torch.minimum(bid, torch.div(cash, unit[:, None], rounding_mode="floor")),
        (cap_stock - stock).clamp_min(0),
    )
    cash_room = torch.div(
        (cap_cash - cash).clamp_min(0), price[:, None], rounding_mode="floor"
    )
    sq = torch.minimum(ask, torch.minimum(stock.clamp_min(0), cash_room))
    sq = torch.where(bq > 0, torch.zeros_like(sq), sq)
    demand = bq.sum(1)
    supply = sq.sum(1)
    vol = torch.minimum(demand, supply)
    buys = _alloc(bq, demand, vol)
    sells = _alloc(sq, supply, vol)
    cn = cash - buys * unit[:, None] + sells * price[:, None]
    sn = stock + buys - sells
    pn = (
        price + (demand > supply).to(torch.int64) - (demand < supply).to(torch.int64)
    ).clamp(1, 1000)
    return cn, sn, torch.where(vol > 0, pn, price), vol, buys.sum(1) * uf
