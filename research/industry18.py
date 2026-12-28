"""Fit a synthetic 10-year mobilization premium on CUDA, with no game data.

One scarce resource constrains a change in industrial policy. Demand grows,
a shock adds upkeep, part of gross production is exempt, and buying out a
shortage carries a premium. This explicitly excludes construction feedback.
"""
import json


def basis(x):
    income,cost,stock,rate,alloys,net=x
    # Fraction of opening monthly production left after expenses, with
    # inventories spread over the term of the policy.
    m=1-rate-cost/income+stock/(120*income)
    return [m*0+1,m,abs(m),abs(m-.08),abs(m+.08),abs(m-.18),
            rate,stock/(120*income),alloys/income,net/income]


def sample(xp,n,seed):
    rand=xp.random.RandomState(seed)
    u=lambda:rand.random_sample(n)
    income=25+90*u()
    cost=income*(.45+.55*u())
    stock=income*(.25+12*u())
    rate=xp.where(u()<.2,.20,.25)
    alloys=6+18*u()
    net=alloys*(1-1.2*u())
    z=xp.stack(basis((income,cost,stock,rate,alloys,net)),axis=1)
    value=xp.zeros(n)
    for _ in range(8):
        exposure=.75+.25*u()
        growth=.04+.23*u()
        shock=.08*u()
        price=1.15+.75*u()
        # Reserve required to service a rising stream of upkeep in four
        # successive periods. Emergency imports make up any stockout.
        def outlay(option):
            bank=stock
            paid=0
            for q in range(4):
                demand=cost*(1+growth*(q+.5)/4+shock*(q==2))
                bank=bank+30*(income*(1-option*rate*exposure)-demand)
                paid=paid+price*xp.maximum(0,-bank)
                bank=xp.maximum(0,bank)
            return paid
        premium=120*rate*alloys*exposure*(2+.6*(net<0))
        value+=(premium-outlay(1)+outlay(0))/(120*income)
    return z,value/8


def train(xp,n=131072,seed=180884):
    z,y=sample(xp,n,seed)
    # The only host solve is a ten-coefficient ridge system.
    import numpy as np
    host=getattr(xp,'asnumpy',np.asarray)
    w=xp.asarray(np.linalg.solve(host(z.T@z)+np.eye(z.shape[1])*.001,host(z.T@y)))
    hold,outcome=sample(xp,n//4,seed+1)
    take=hold@w>0
    return dict(seed=seed,count=n,holdout=n//4,weights=w.tolist(),
                agreement=float(xp.mean(take==(outcome>0))),
                taken=int(take.sum()),regret=float(xp.mean(xp.maximum(0,outcome)-take*outcome)))


if __name__=='__main__':
    import cupy as cp
    report=train(cp)
    report['device']=cp.cuda.runtime.getDeviceProperties(0)['name'].decode()
    print(json.dumps(report,allow_nan=False))
