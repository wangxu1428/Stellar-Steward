"""Cross-check ledger14 against closed-form monthly balances on CPU workers."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
from itertools import islice
import json
import time

if __package__:
    from . import ledger14 as model
else:
    import ledger14 as model


def independent(x):
    second, reinforce, first_done, second_done, mask = x[55:]
    loss = [0, 0, x[43], x[42], x[44], 0]
    flags = cost = 0
    needs, orders, close = [], [], []
    gaps, reserve = [], []
    for r in range(6):
        # Sum every cash flow due through t. Completed projects affect next month.
        path = [x[r] + t*x[6+r] - x[12+r] - (t >= second)*x[18+r] -
                (t >= reinforce)*x[24+r] + max(t-first_done, 0)*x[30+r] +
                max(t-second_done, 0)*x[36+r] - t//3*loss[r] for t in range(25)]
        if path[0] < 0:
            flags |= model.UPFRONT
        if r < 5:
            need = max(0, -min(v//(1000*t) for t,v in enumerate(path) if t))
            tradable = mask & (1 << r)
            qty = min(x[45+r], need) if tradable else 0
            needs.append(need)
            orders.append(qty)
            if qty < need:
                flags |= model.CAP if tradable else model.LOCKED
            cost += qty*x[50+r]
            rate = 1000*qty
        else:
            rate = -cost
        for t, value in enumerate(path):
            stock = value + t*rate
            if stock < 0:
                gaps.append((t,r,-stock))
                if t and r == 5:
                    flags |= model.CASH
            if r == 5 and t < 24 and stock < cost:
                reserve.append((t,cost-stock))
                flags |= model.PREPAY
        close.append(stock)
    missing = (-1,-1,0)
    cut = min((g for g in gaps if g[0] and g[1]<5), default=missing)
    return (*needs,*orders,*close,cost,flags,*min(gaps,default=missing),
            *min(reserve,default=(-1,0)),*cut)


def check(job):
    seed, size, skip = job
    totals = Counter()
    for i, row in enumerate(islice(model.scenarios(size+skip,seed), skip, None), skip):
        expected, actual = independent(row), model._reference(row)
        if expected != actual:
            raise ValueError((seed,i,expected,actual))
        totals['count'] += 1
        totals['feasible'] += int(actual[17] == 0)
        totals['orders'] += int(any(actual[5:10]))
    if totals['count'] != size:
        raise RuntimeError('truncated batch')
    return totals


def run(workers, shards, size, seed):
    if not 1 <= workers <= shards <= 1024 or not 1 <= size <= 65536:
        raise ValueError('invalid batch dimensions')
    jobs = [(seed+i,size,len(model.traps()) if i else 0) for i in range(shards)]
    start = time.perf_counter()
    total = Counter()
    with ProcessPoolExecutor(workers) as pool:
        for result in pool.map(check, jobs):
            total.update(result)
    return dict(total, fields=total['count']*model.OUT, workers=workers, shards=shards,
                size=size, seed=seed, seconds=round(time.perf_counter()-start,3))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key, default in [('workers',8),('shards',16),('size',2048),('seed',28199016)]:
        p.add_argument('--'+key,type=int,default=default)
    print(json.dumps(run(**vars(p.parse_args()))))
