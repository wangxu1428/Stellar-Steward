"""Independent CPU check of emergency imports against running maximum deficit.

Accept the frozen ten-coefficient model as data. No game state leaves the lab.
"""
import json
import math
import random
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
if __package__:
    from .industry18 import basis
else:
    from industry18 import basis


def delivery(steps,stock):
    bank=stock
    balance=stock
    bought=peak=0.
    for step in steps:
        bank+=step
        if bank<0:
            bought-=bank
            bank=0.
        balance+=step
        peak=max(peak,-balance)
        if abs(bought-peak)>1e-7 or abs(bank-(balance+peak))>1e-7:
            raise ArithmeticError('Mismatch with peak deficit')
    return bought


def check(args):
    seed,n,w=args
    rng=random.Random(seed)
    total=Counter()
    for _ in range(n):
        inc=rng.uniform(25,115)
        cost=inc*rng.uniform(.45,1.02)
        stock=inc*rng.uniform(.25,12.25)
        rate=rng.choice((.2,.25))
        alloy=rng.uniform(6,24)
        net=alloy*rng.uniform(-.2,1)
        x=inc,cost,stock,rate,alloy,net
        rule=inc*(1-rate)-cost+stock/24>=0
        learned=math.fsum(a*b for a,b in zip(w,basis(x),strict=True))>0
        # Independent stress mix. A supply disruption can begin in any year.
        exposure=rng.uniform(.65,1.)
        growth=rng.uniform(.02,.32)
        shock=rng.randrange(10)
        price=rng.uniform(1.15,2.35)
        base=[12*(inc-cost*(1+growth*(i+.5)/10+.2*(i==shock))) for i in range(10)]
        extra=delivery([v-12*inc*rate*exposure for v in base],stock)-delivery(base,stock)
        premium=120*rate*alloy*exposure*(2+.6*(net<0))-price*extra
        total['count']+=1
        total['disagree']+=rule!=learned
        for label,action in [('rule',rule),('learned',learned)]:
            total[label+'_wrong']+=action!=(premium>0)
            total[label+'_loss_milli']+=round(1000*(max(premium,0)-premium*action))
    return total


def run(weights,workers=8,shards=128,size=65536,seed=28199400):
    if len(weights)!=10 or not all(map(math.isfinite,weights)):
        raise ValueError('Invalid coefficient vector')
    total=Counter()
    start=time.monotonic()
    with ProcessPoolExecutor(workers) as pool:
        for result in pool.map(check,[(seed+i,size,weights) for i in range(shards)]):
            total.update(result)
    return dict(total,workers=workers,seed=seed,fields=40*total['count'],
                seconds=round(time.monotonic()-start,2))


if __name__=='__main__':
    import sys
    print(json.dumps(run(json.loads(sys.argv[1]))))
