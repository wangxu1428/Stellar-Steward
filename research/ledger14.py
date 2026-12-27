"""A 24-month, fixed-order cash-flow experiment. No game installation required.

Stocks, net flows, costs, quarterly losses and unit quotes are integer milli.
Resource order is minerals, energy, food, alloys, crystals, trade (MEFACT).
Only MEFAC can be bought. Order quantities and caps are *whole* units/month.
Quarterly loss tuples use A,F,C. Trade is the only settlement currency.

Month 0 pays all immediate costs. At t=1..24 exactly t receipts and orders
have settled, then quarterly losses and all payments due at t have occurred.
An upgrade completed at d first affects the receipt at d+1. Trade must cover
the next purchase before its receipt, even on day zero. No advance sales,
partial fills, recovery after insolvency, dynamic prices or stock limits.
For infeasible plans the reported end balances are signed projections with
orders clipped to permissions and caps, even after an unfunded payment.

Run python research/ledger14.py for a CPU reference sample, or add --gpu
for an exact CPU vs CUDA comparison. Only --gpu imports NumPy and CuPy.
"""
import argparse
from array import array
import json
import random
import time

RESOURCES = "MEFACT"
MONTHS = 24
UNIT = 1000
WIDTH, OUT = 60, 26
UPFRONT, LOCKED, CAP, CASH, PREPAY = 1, 2, 4, 8, 16
REASONS = {UPFRONT: "upfront", LOCKED: "untradable", CAP: "order_cap",
           CASH: "trade_negative", PREPAY: "trade_reserve"}
ZERO = (0,) * 6
SEED = 28199014


def scenario(*, stock=ZERO, income=ZERO, build0=ZERO, build1=ZERO,
             reinforcement=ZERO, delta0=ZERO, delta1=ZERO, loss=(0, 0, 0),
             cap=(1000000,) * 5, price=(1000,) * 5, m1=0, start=0,
             done0=24, done1=24, tradable=31):
    """Pack a row. Bit i of tradable allows purchases of MEFAC[i].

    Dates above 24 for completion are allowed. Costs are fixed independently
    of completion. Set an absent project's costs and deltas to zero.
    """
    def vector(x, size, lo=0, hi=10**9):
        if len(x) != size or any(type(v) is not int or not lo <= v <= hi for v in x):
            raise ValueError(f"expected {size} integers in [{lo},{hi}]")
        return tuple(x)

    vector((m1, start), 2, 0, MONTHS)
    vector((done0, done1), 2)
    vector((tradable,), 1, 0, 31)
    if done1 < m1:
        raise ValueError("project 1 cannot finish before its start")
    # Bounds ensure that even 24 * 5 * cap * price fits signed 64 bits.
    return (vector(stock, 6) + vector(income, 6, -10**9) +
            vector(build0, 6) + vector(build1, 6) + vector(reinforcement, 6) +
            vector(delta0, 6, -10**9) + vector(delta1, 6, -10**9) +
            vector(loss, 3) + vector(cap, 5, 0, 1000000) + vector(price, 5, 1) +
            (m1, start, done0, done1, tradable))


def _minimum_order(path):
    """Independent CPU oracle. Search whole orders without a prefix ratio."""
    if min(path[1:]) >= 0:
        return 0
    def covers(order):
        delivered = 0
        step = order * UNIT
        for t in range(1, MONTHS + 1):
            delivered += step
            if path[t] + delivered < 0:
                return False
        return True
    low, high = 0, 1
    while not covers(high):
        low, high = high, high * 2
    while high - low > 1:
        mid = (low + high) // 2
        if covers(mid):
            high = mid
        else:
            low = mid
    return high


def _reference(x):
    # Build each raw path incrementally. A bill at t=0 is not deferred.
    m1, start, done0, done1, tradable = x[55:]
    losses = (0, 0, x[43], x[42], x[44], 0)
    required, orders, end = [], [], []
    flags = monthly = 0
    short = cut = (25, -1, 0)
    reserve = (-1, 0)
    for r in range(6):
        balance = x[r] - x[12+r]
        rate = x[6+r]
        path = []
        for t in range(25):
            if t:
                if t == done0 + 1:
                    rate += x[30+r]
                if t == done1 + 1:
                    rate += x[36+r]
                balance += rate
                if t % 3 == 0:
                    balance -= losses[r]
            if t == m1:
                balance -= x[18+r]
            if t == start:
                balance -= x[24+r]
            path.append(balance)
        if path[0] < 0:
            flags |= UPFRONT
        if r < 5:
            need = _minimum_order(path)
            allowed = bool(tradable & (1 << r))
            order = min(need, x[45+r]) if allowed else 0
            if order < need:
                flags |= CAP if allowed else LOCKED
            required.append(need)
            orders.append(order)
            monthly += order * x[50+r]
            step = order * UNIT
        else:
            step = -monthly

        paid = 0
        for t, raw in enumerate(path):
            value = raw + paid
            if value < 0:
                short = min(short, (t, r, -value))
                if r < 5 and t > 0:
                    cut = min(cut, (t, r, -value))
                if r == 5 and t > 0:
                    flags |= CASH
            # Separate prepayment check. There is no 25th purchase.
            if r == 5 and t < MONTHS and value < monthly and reserve[0] < 0:
                reserve = (t, monthly - value)
                flags |= PREPAY
            paid += step
        end.append(value)
    empty = (-1, -1, 0)
    return tuple(required + orders + end + [monthly, flags]) + (
        short if short[0] != 25 else empty) + reserve + (
        cut if cut[0] != 25 else empty)


def explain(y):
    """Decode a result. Earlier month then MEFACT order breaks ties."""
    def shortage(k):
        if y[k] < 0:
            return None
        return dict(month=y[k], resource=RESOURCES[y[k+1]], missing=y[k+2])
    def amounts(values):
        return dict(zip(RESOURCES, values))
    return dict(required=amounts(y[:5]), orders=amounts(y[5:10]),
                end=amounts(y[10:16]), monthly_trade=y[16], feasible=not y[17],
                reasons=[name for bit, name in REASONS.items() if y[17] & bit],
                first=min((t for t in (y[18], y[21]) if t >= 0), default=None),
                first_short=shortage(18), first_cut=shortage(23),
                first_reserve=None if y[21] < 0 else
                dict(month=y[21], resource="T", missing=y[22]))


def evaluate(row):
    """Use a packed scenario. Results include required and clipped orders."""
    return explain(_reference(row))


# Column-major inputs and outputs make adjacent lanes read adjacent cases.
# Each thread solves one path using closed-form balances, no CPU-side orders.
CUDA = r"""
typedef long long I;
extern "C" __global__ void ledger24(const I* x, I* y, const int n) {
    const int i = blockDim.x * blockIdx.x + threadIdx.x;
    if (i >= n) return;
    #define X(k) x[(I)(k)*n+i]
    #define Y(k) y[(I)(k)*n+i]
    const I m1=X(55), start=X(56), d0=X(57), d1=X(58), permit=X(59);
    I bill=0, flags=0;
    I first=25, who=-1, gap=0, pre=-1, reserveGap=0;
    I cut=25, which=-1, cutGap=0;
    for (int r=0; r<6; ++r) {
        const I base=X(r)-X(12+r), income=X(6+r), b=X(18+r), ship=X(24+r);
        const I add0=X(30+r), add1=X(36+r);
        const I q=(r==3 ? X(42) : r==2 ? X(43) : r==4 ? X(44) : 0);
        const bool allowed=(permit & (1LL << r)) != 0;
        const I limit=(r<5 && allowed) ? X(45+r) : 0;
        I need=0, raw=0;
        for (int t=0; t<=24; ++t) {
            raw=base + t*income + (t>d0 ? (t-d0)*add0 : 0)
                    + (t>d1 ? (t-d1)*add1 : 0) - (t/3)*q
                    - (t>=m1 ? b : 0) - (t>=start ? ship : 0);
            I value=raw;
            if (r<5) {
                if (t>0 && raw<0) {
                    const I divisor=1000LL*t;
                    const I req=(-raw+divisor-1)/divisor;
                    if (req>need) need=req;
                    // A negative balance at the maximum allowed purchase
                    // is also the exact deficit at the clipped optimum.
                    value=raw + divisor*limit;
                    if (value<0 && t<cut) {
                        cut=t; which=r; cutGap=-value;
                    }
                }
            } else {
                value=raw-t*bill;
                if (value<0 && t>0) flags |= 8;
                // Independent reserve test can be changed after live calibration.
                if (t<24 && value<bill && pre<0) {
                    flags |= 16; pre=t; reserveGap=bill-value;
                }
            }
            if (value<0) {
                if (t==0) flags |= 1;
                if (t<first) { first=t; who=r; gap=-value; }
            }
        }
        if (r<5) {
            const I order=need<limit ? need : limit;
            if (order<need) flags |= (allowed ? 4 : 2);
            Y(r)=need; Y(5+r)=order; Y(10+r)=raw+24000LL*order;
            bill+=order*X(50+r);
        } else {
            Y(15)=raw-24*bill;
        }
    }
    Y(16)=bill; Y(17)=flags;
    Y(18)=first==25 ? -1 : first; Y(19)=who; Y(20)=gap;
    Y(21)=pre; Y(22)=reserveGap; Y(23)=cut==25 ? -1 : cut;
    Y(24)=which; Y(25)=cutGap;
    #undef X
    #undef Y
}
"""


def traps():
    """Named deterministic cases included before the synthetic sample."""
    return [
        ("cash_before_receipt", scenario(income=(-1, 0, 0, 0, 0, 1000))),
        ("future_cannot_pay", scenario(build0=(1, 0, 0, 0, 0, 0),
                                       income=(1000, 0, 0, 0, 0, 0))),
        ("last_month", scenario(stock=(0, 0, 0, 0, 0, 24000), start=24,
                                  reinforcement=(0, 0, 0, 24000, 0, 0))),
        ("over_by_one", scenario(stock=(0, 0, 0, 0, 0, 24000), start=24,
                                  reinforcement=(0, 0, 0, 24001, 0, 0),
                                  cap=(0, 0, 0, 1, 0))),
        ("crystal_locked", scenario(loss=(0, 0, 1), tradable=15)),
        ("same_day_costs", scenario(stock=(1000, 0, 0, 0, 0, 0),
                                     build0=(300, 0, 0, 0, 0, 0),
                                     build1=(400, 0, 0, 0, 0, 0),
                                     reinforcement=(301, 0, 0, 0, 0, 0))),
        ("late_output", scenario(stock=(0, 0, 0, 0, 0, 48000), done0=3,
                                 delta0=(0, 0, 0, 9000, 0, 0),
                                 loss=(3001, 0, 0))),
        ("int64", scenario(income=(-10**9,) * 5 + (0,),
                           price=(10**9,) * 5)),
    ]


def scenarios(count, seed=SEED):
    rng = random.Random(seed)
    fixed = traps()
    for _, row in fixed[:count]:
        yield row
    def vec(length, low, high):
        return tuple(rng.randint(low, high) for _ in range(length))
    for i in range(len(fixed), count):
        m1, start = vec(2, 0, 24)
        rich = i % 4 == 0
        stock = vec(5, 12000, 70000) + (rng.randint(0, 150000),)
        yield scenario(stock=stock, income=vec(5, -4000, 5000) +
                       (rng.randint(-2500, 19000) if not rich else 130000,),
                       build0=vec(6, 0, 9000), build1=vec(6, 0, 15000),
                       reinforcement=vec(6, 0, 24000), m1=m1, start=start,
                       done0=rng.randint(0, 26), done1=m1+rng.randint(0, 14),
                       delta0=vec(6, -2500, 3500), delta1=vec(6, -2500, 3500),
                       loss=vec(3, 0, 9000), price=vec(5, 200, 7000),
                       cap=(200,) * 5 if rich else vec(5, 0, 13),
                       tradable=31 if rich or i % 3 else rng.randint(0, 31))


def gpu_check(data, expected, n):
    import numpy as np
    import cupy as cp

    host = np.frombuffer(data, dtype=np.int64).reshape(n, WIDTH)
    gold = np.frombuffer(expected, dtype=np.int64).reshape(n, OUT)
    kernel = cp.RawKernel(CUDA, "ledger24", options=("-std=c++11",))
    src = cp.asarray(np.ascontiguousarray(host.T))
    dst = cp.empty((OUT, n), dtype=cp.int64)
    threads = 128
    kernel(((n + threads - 1) // threads,), (threads,), (src, dst, np.int32(n)))
    result = cp.asnumpy(dst).T
    different = result != gold
    bad = np.flatnonzero(different.any(axis=1))
    dev = cp.cuda.runtime.getDeviceProperties(cp.cuda.Device().id)["name"]
    info = dict(device=dev.decode() if isinstance(dev, bytes) else str(dev),
                errors=int(bad.size), field_errors=int(different.sum()),
                compared_fields=n*OUT)
    if bad.size:
        j = int(bad[0])
        info["mismatch"] = dict(index=j, row=host[j].tolist(),
                                reference=gold[j].tolist(), gpu=result[j].tolist())
    return info


def run(count, seed=SEED, gpu=False):
    if count < 1:
        raise ValueError("count must be positive")
    begin = time.perf_counter()
    data, expected = array("q"), array("q")
    totals = dict.fromkeys(REASONS.values(), 0)
    feasible, orders = 0, 0
    first = None
    for row in scenarios(count, seed):
        y = _reference(row)
        if first is None:
            first = explain(y)
        if gpu:
            data.extend(row)
            expected.extend(y)
        feasible += not y[17]
        orders += bool(y[16])
        for flag, reason in REASONS.items():
            totals[reason] += bool(y[17] & flag)
    summary = dict(device="CPU", count=count, seed=seed, months=MONTHS,
                   mode="cpu_vs_cuda" if gpu else "reference_only",
                   errors=None, compared_fields=0, feasible=feasible,
                   cases_with_orders=orders, reasons=totals,
                   traps=min(count, len(traps())), first_example=first,
                   reference_seconds=round(time.perf_counter()-begin, 3))
    if gpu:
        summary.update(gpu_check(data, expected, count))
    summary["seconds"] = round(time.perf_counter()-begin, 3)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--count", type=int)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--gpu", action="store_true")
    args = p.parse_args()
    count = args.count if args.count is not None else (65536 if args.gpu else 2048)
    output = run(count, args.seed, args.gpu)
    print(json.dumps(output, separators=(",", ":")), flush=True)
    if output["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
