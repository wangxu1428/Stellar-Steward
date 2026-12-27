"""Single-hub supply pressure from day 0 (2250.01.01), in whole game days.

Each row is one homogeneous ship design. A loss is an explicit assumed count
at an offset from initial contact, capped by ships present while work remains.
Incoming work is also explicit: one active equivalent ship can do one ship-day
per day. No formula derives loss or workload from fleets, difficulty or dates.

At each boundary: deliver ships, settle monthly net income, apply incoming
work and losses, fund starts on available lanes, then accrue combat work.
The closing day only settles arrivals and income. An unavoidable negative
stock stops that row immediately. A short order waits instead of borrowing.
Stock, monthly net income and single-hull costs are integer milli-units in
ledger14 MEFACT order. Income already includes assumed upkeep. No trading,
inventory caps, tactical movement, retreats or changing maintenance rates.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
import random
import time

import numpy as np


RESOURCES = "MEFACT"
SEED = 281990524
UNIT = 1000
ZERO = (0,) * 6
_COL = ("contact_day", "observed_until", "cash_failure_day", "first_loss_day",
        "first_order_day", "first_launch_day", "first_return_day", "first_restored_day",
        "first_front_gap_day", "first_stock_wait_day", "first_lane_wait_day",
        "active_days", "front_gap_days", "stock_wait_days", "lane_wait_days",
        "destroyed", "started", "launched", "returned", "front", "peak_missing",
        "work_processed", "work_left", "work_added", "continuous_contact_days")
_OUT = _COL + tuple(k + "_" + r for k in ("end", "low") for r in RESOURCES)


@dataclass(frozen=True)
class Scenario:
    """losses and waves are (whole days after contact, amount) pairs.

    slots means independent identical shipyard lanes, busy until queue_days.
    request_delay_days is a loss-to-order release delay. reinforcement_days
    is a direct yard-to-hub trip, not an addition to outbound_days.
    """
    ships: int
    slots: int
    build_days: int
    outbound_days: int
    reinforcement_days: int
    stock: tuple[int, ...]
    income: tuple[int, ...]
    cost: tuple[int, ...]
    work_ship_days: int
    losses: tuple[tuple[int, int], ...]
    waves: tuple[tuple[int, int], ...] = ()
    queue_days: int = 0
    request_delay_days: int = 0
    horizon_days: int = 720

    def __post_init__(self):
        def integer(x, lo=0, hi=10**9):
            if type(x) is not int or not lo <= x <= hi:
                raise ValueError("invalid integer for pressure scenario")
        integer(self.ships, 1, 10**6)
        integer(self.slots, 0, 10**6)
        integer(self.horizon_days, 1, 3600)
        integer(self.build_days, 1)
        integer(self.work_ship_days, 0, 10**12)
        for t in (self.outbound_days, self.reinforcement_days, self.queue_days, self.request_delay_days):
            integer(t)
        for vec, lo in ((self.stock, 0), (self.income, -10**12), (self.cost, 0)):
            if len(vec) != 6:
                raise ValueError("MEFACT requires six resources")
            for x in vec:
                integer(x, lo, 10**12)
        for events in (self.losses, self.waves):
            if len(events) > 4096:
                raise ValueError("too many events")
            for when, amount in events:
                integer(when)
                integer(amount, 0, 10**12)


def _pack(rows):
    horizon = rows[0].horizon_days
    step = math.gcd(30, horizon)
    for row in rows:
        if row.horizon_days != horizon:
            raise ValueError("batch rows must share a horizon")
        step = math.gcd(step, row.outbound_days, row.reinforcement_days, row.build_days,
                        row.queue_days, row.request_delay_days)
        for event in (row.losses, row.waves):
            for day, _ in event:
                step = math.gcd(step, day)
    frames = horizon // step + 1
    if frames * len(rows) > 6_000_000:
        raise ValueError("split the batch into smaller chunks")
    meta = np.asarray([(r.ships, r.slots, r.build_days//step, r.outbound_days//step,
                        r.reinforcement_days//step, r.queue_days//step,
                        r.request_delay_days//step, r.work_ship_days) for r in rows], dtype=np.int64)
    event_grid = np.zeros((2, frames, len(rows)), dtype=np.int64)
    for i, row in enumerate(rows):
        for kind, events in enumerate((row.losses, row.waves)):
            for offset, amount in events:
                if row.outbound_days + offset < horizon:
                    event_grid[kind, (row.outbound_days + offset)//step, i] += amount
    return (step, meta, event_grid,
            *(np.asarray([getattr(r, k) for r in rows], dtype=np.int64) for k in ("stock","income","cost")))


def _simulate(packed, torch=None):
    """Exact integer event lattice. No Python condition depends on a device scalar."""
    step, meta, grid, stock, net, cost = packed
    frames, count = grid.shape[1:]
    if torch is not None:
        meta, grid, stock, net, cost = (torch.as_tensor(a, device="cuda") for a in (meta,grid,stock,net,cost))
        index = torch.arange(count, device="cuda")
        where, lower = torch.where, torch.minimum
    else:
        index = np.arange(count)
        where, lower = np.where, np.minimum
    ships, slots, build, outbound, travel, queue, delay, left = meta.T
    zero = ships * 0
    absent = zero - 1
    front = lost = started = launched = arrived = ready = peak = zero
    active_days = gap_days = stock_days = lane_days = processed = continuous = zero
    contact = failure = first_loss = first_start = first_launch = first_return = absent
    restored = empty = first_stock = first_lane = absent
    added, low = left, stock
    orders, losses = grid[0] * 0, grid[0] * 0
    safe_cost = where(cost > 0, cost, 1)

    def first(old, mask):
        return where((old < 0) & mask, day, old)

    def due(history, lag):
        return where(tick >= lag, history[(tick - lag).clip(0, None), index], 0)

    for tick in range(frames):
        day = step * tick
        running = failure < 0
        reaching = running & (tick == outbound)
        contact = first(contact, reaching)
        completed = where(running, due(orders, build), 0)
        # Use the original start history. Never add the outbound trip to
        # replacements or hold lanes while a completed ship is travelling.
        returns = where(running, due(orders, build + travel), 0)
        first_launch = first(first_launch, completed > 0)
        first_return = first(first_return, returns > 0)
        launched = launched + completed
        arrived = arrived + returns
        front = front + where(reaching, ships, 0) + returns
        if day and not day % 30:
            stock = stock + where(running[:,None], net, 0)
            low = lower(low, stock)
            failure = first(failure, (stock < 0).any(1))
            running = failure < 0
        if tick == frames - 1:
            restored = first(restored, running & (lost > 0) & (arrived == lost))
            break
        wave = where(running, grid[1,tick], 0)
        left, added = left + wave, added + wave
        engaged = running & (tick >= outbound) & (left > 0)
        hit = where(engaged, lower(front, grid[0,tick]), 0)
        losses[tick] = hit
        front, lost = front - hit, lost + hit
        first_loss = first(first_loss, hit > 0)
        restored = first(restored, running & (lost > 0) & (arrived == lost))
        missing = lost - arrived
        peak = where(missing > peak, missing, peak)
        ready = ready + due(losses, delay)
        lanes = where(running & (tick >= queue), slots - (started - launched), 0)
        can_fund = where(cost > 0, stock.clip(0,None) // safe_cost, slots[:,None])
        affordable = (torch.amin(can_fund, dim=1) if torch is not None else can_fund.min(axis=1))
        requested = lower(ready, lanes)
        order = lower(requested, affordable)
        orders[tick] = order
        ready, started = ready - order, started + order
        first_start = first(first_start, order > 0)
        waiting_cash = running & (order < requested)
        waiting_lane = running & (ready + order > lanes)
        first_stock = first(first_stock, waiting_cash)
        first_lane = first(first_lane, waiting_lane)
        stock_days = stock_days + where(waiting_cash, step, 0)
        lane_days = lane_days + where(waiting_lane, step, 0)
        stock = stock - order[:,None] * cost
        low = lower(low, stock)
        stalled = engaged & (front == 0)
        empty = first(empty, stalled)
        gap_days = gap_days + where(stalled, step, 0)
        served = where(engaged, lower(left, front * step), 0)
        duration = (served + front - 1).clip(0,None) // front.clip(1,None)
        continuous = continuous + where(continuous == day - outbound*step, duration, 0)
        active_days = active_days + duration
        processed, left = processed + served, left - served

    values = (contact, where(failure < 0, day, failure), failure, first_loss, first_start,
              first_launch, first_return, restored, empty, first_stock, first_lane, active_days,
              gap_days, stock_days, lane_days, lost, started, launched, arrived, front, peak,
              processed, left, added, continuous, *stock.T, *low.T)
    if torch is not None:
        return torch.stack(values, dim=1).cpu().numpy()
    return np.stack(values, axis=1)


def _device(gpu):
    if not gpu:
        return None
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA requested but not available")
    return torch


def _describe(row):
    d = dict(zip(_OUT, map(int, row)))
    d["stock"] = [d.pop("end_"+r) for r in RESOURCES]
    d["minimum"] = [d.pop("low_"+r) for r in RESOURCES]
    d["unfunded_or_waiting"] = d["destroyed"] - d["started"]
    d["building"] = d["started"] - d["launched"]
    d["in_transit"] = d["launched"] - d["returned"]
    d["unreplaced"] = d["destroyed"] - d["returned"]
    return d


def evaluate(row: Scenario, *, gpu=False) -> dict:
    """Single controlled case. Missing event dates are -1."""
    return _describe(_simulate(_pack([row]), _device(gpu))[0])

def _scalar(row):
    """Independent daily event queues for validating sampled batch rows."""
    from collections import Counter
    events, waves, release, finish, arrive = (Counter() for _ in range(5))
    for offset, amount in row.losses:
        events[row.outbound_days + offset] += amount
    for offset, amount in row.waves:
        waves[row.outbound_days + offset] += amount
    d = {k: (-1 if k.endswith("_day") else 0) for k in _COL}
    d["work_left"] = d["work_added"] = row.work_ship_days
    wallet = list(row.stock)
    low = wallet.copy()
    busy = ready = 0

    def note(key):
        if d[key] < 0:
            d[key] = day

    for day in range(row.horizon_days + 1):
        d["observed_until"] = day
        if day == row.outbound_days:
            d["contact_day"] = day
            d["front"] += row.ships
        if finish[day]:
            note("first_launch_day")
            d["launched"] += finish[day]
            busy -= finish[day]
        if arrive[day]:
            note("first_return_day")
            d["returned"] += arrive[day]
            d["front"] += arrive[day]
        if day and day % 30 == 0:
            wallet = [v + x for v, x in zip(wallet, row.income)]
            low = list(map(min, low, wallet))
            if min(wallet) < 0:
                d["cash_failure_day"] = day
                break
        if day < row.horizon_days:
            d["work_left"] += waves[day]
            d["work_added"] += waves[day]
            if events[day] and d["work_left"] and d["front"]:
                killed = min(events[day], d["front"])
                d["front"] -= killed
                d["destroyed"] += killed
                note("first_loss_day")
                release[day + row.request_delay_days] += killed
        missing = d["destroyed"] - d["returned"]
        if not missing and d["destroyed"]:
            note("first_restored_day")
        d["peak_missing"] = max(d["peak_missing"], missing)
        if day == row.horizon_days:
            break
        ready += release[day]
        free = row.slots - busy if day >= row.queue_days else 0
        if ready > free:
            note("first_lane_wait_day")
            d["lane_wait_days"] += 1
        for _ in range(min(free, ready)):
            if any(a < b for a, b in zip(wallet, row.cost)):
                note("first_stock_wait_day")
                d["stock_wait_days"] += 1
                break
            note("first_order_day")
            wallet = [a - b for a, b in zip(wallet, row.cost)]
            low = list(map(min, low, wallet))
            busy += 1
            ready -= 1
            d["started"] += 1
            finish[day + row.build_days] += 1
            arrive[day + row.build_days + row.reinforcement_days] += 1
        if day >= row.outbound_days and d["work_left"]:
            amount = min(d["work_left"], d["front"])
            if amount:
                d["active_days"] += 1
                if d["continuous_contact_days"] == day - row.outbound_days:
                    d["continuous_contact_days"] += 1
                d["work_processed"] += amount
                d["work_left"] -= amount
            else:
                note("first_front_gap_day")
                d["front_gap_days"] += 1
    return tuple(d[k] for k in _COL) + tuple(wallet) + tuple(low)


def _cases(rng, n):
    """Synthetic workload grid, not fitted to any battle or save."""
    pick = rng.choice
    for _ in range(n):
        hulls = rng.randint(4, 150)
        first, every = pick((0, 15, 30)), pick((30, 60, 90))
        food = pick((0, 0, 100, 300))
        yield Scenario(
            ships=hulls, slots=pick((0, 1, 2, 4, 6, 10, 20, 24)), build_days=pick((60, 75, 90, 120, 240, 480)),
            outbound_days=pick((0, 30, 90, 180)), reinforcement_days=pick((0, 30, 60, 120)),
            queue_days=pick((0, 30, 90)), request_delay_days=pick((0, 15, 30)),
            stock=(0, rng.randint(0, 10000)*UNIT, rng.randint(0, 4000)*UNIT,
                   rng.randint(0, 16000)*UNIT, rng.randint(0, 50)*UNIT, 0),
            income=(0, rng.randint(-400, 400)*UNIT, rng.randint(0, 250)*UNIT,
                    rng.randint(0, 800)*UNIT, rng.randint(0, 4)*UNIT, 0),
            cost=(0, 0, food*UNIT, pick((80, 120, 300, 750))*UNIT, pick((0, 1, 3))*UNIT, 0),
            work_ship_days=hulls*rng.randint(40, 720),
            losses=tuple((first + k*every, rng.randint(0, max(1, hulls//3))) for k in range(8)),
            waves=((180, hulls*pick((0, 60))), (360, hulls*pick((0, 90)))),
        )


def _violations(packed, out):
    _, meta, _, stock, net, cost = packed
    x = dict(zip(_OUT, out.T))
    end = out[:,len(_COL):len(_COL)+6]
    expected = stock + (x["observed_until"]//30)[:,None]*net - x["started"][:,None]*cost
    return ((expected != end).any(1)
            | (x["work_processed"] + x["work_left"] != x["work_added"])
            | (x["returned"] > x["launched"]) | (x["launched"] > x["started"])
            | (x["started"] > x["destroyed"]) | (x["started"] - x["launched"] > meta[:,1])
            | (x["continuous_contact_days"] > x["active_days"])
            | (x["front"] + x["destroyed"] - x["returned"] != np.where(x["contact_day"] >= 0, meta[:,0], 0))
            | ((x["cash_failure_day"] < 0) & (end < 0).any(1)))


def run(count=65536, gpu=False):
    """Check all conservation identities, 32 daily reference paths and optional CUDA parity."""
    from dataclasses import asdict
    if type(count) is not int or count < 1:
        raise ValueError("positive scenario count required")
    backend = _device(gpu)
    start = time.perf_counter()
    rng = random.Random(SEED)
    errors = checked = cross = 0
    keys = ("cash_failure_day", "first_stock_wait_day", "first_lane_wait_day", "first_front_gap_day")
    events = dict.fromkeys(keys, 0)
    sample = None
    for offset in range(0, count, 16384):
        rows = list(_cases(rng, min(16384, count - offset)))
        packed = _pack(rows)
        cpu = _simulate(packed)
        out = cpu if backend is None else _simulate(packed, backend)
        wrong = _violations(packed, out)
        if backend is not None:
            wrong |= (cpu != out).any(axis=1)
            cross += out.size
        for i in range(min(len(rows), 32 - checked)):
            wrong[i] |= not np.array_equal(_scalar(rows[i]), out[i])
            checked += 1
        errors += int(wrong.sum())
        for k in keys:
            events[k] += int((out[:,_OUT.index(k)] >= 0).sum())
        if sample is None:
            sample = dict(inputs=asdict(rows[0]), outputs=_describe(out[0]))
    return dict(device="CPU" if backend is None else "CUDA: " + backend.cuda.get_device_name(),
                count=count, errors=errors, seed=SEED, reference_rows=checked,
                compared_fields=int(cross), seconds=round(time.perf_counter()-start, 4),
                assumptions=dict(start="2250.01.01", horizon_days=720, resources=RESOURCES,
                                 units="integer milli", income="monthly net including upkeep",
                                 work="synthetic ship-days at a single hub",
                                 losses="explicit scenario counts and days after contact",
                                 waves="additional synthetic ship-days after contact",
                                 trips="outbound and direct yard-to-hub are separate",
                                 missing_day=-1),
                rows_with_event=events, first_example=sample)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=65536)
    parser.add_argument("--gpu", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.count, gpu=args.gpu), ensure_ascii=False, allow_nan=False))
