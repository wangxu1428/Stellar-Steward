"""Fit a policy table by sampling adverse war outcomes on-device.

For each synthetic opening, optimize mean and lower-tail utility on one set
of shocks. Test both policies on a disjoint shock stream for the SAME opening.
This tests sensitivity to shocks. It provides no unseen-country generalization.
"""
import json
import time
if __package__:
    from . import warstress18 as war
else:
    import warstress18 as war


def simulate(xp,x,draws,rng):
    size=(len(x)*draws,1)
    shocks=tuple(rng.uniform(a,b,size) for a,b in
                 ((.73,1.31),(.68,1.42),(.70,1.16)))
    score=war.simulate(xp,xp.repeat(x,draws,axis=0),shocks)['utility']
    scores=score.reshape(len(x),draws,8)
    return scores.mean(1),xp.sort(scores,axis=1)[:,:max(1,draws//10),:].mean(1)


def run(xp,count=65536,batch=1024,draws=128,seed=18765):
    if not 1<=batch<=count or count%batch or draws<10:
        raise ValueError('Incomplete batch or too few shocks')
    train,test=(xp.random.RandomState(seed+i) for i in (1,2))
    x,_,_=war.war17.sample(xp,count,seed,shift=True)
    total=xp.zeros((3,3),dtype=xp.float64)
    start=time.monotonic()
    ix=xp.arange(batch)[:,None]
    for i in range(0,count,batch):
        opening=x[i:i+batch]
        ordinary=war.plan(xp,opening)
        mean,tail=simulate(xp,opening,draws,train)
        picks=xp.stack((ordinary,mean.argmax(1),tail.argmax(1)),axis=1)
        actual,low=simulate(xp,opening,draws,test)
        total+=xp.stack((actual[ix,picks].sum(0),low[ix,picks].sum(0),
                         (picks!=ordinary[:,None]).sum(0)),axis=1)
    if not xp.isfinite(total).all():
        raise ArithmeticError('Selected illegal action')
    return dict(openings=count,draws=draws,seed=seed,paths=2*count*draws,
                seconds=round(time.monotonic()-start,3),
                policies={k:dict(mean=v/count,low_decile=t/count,changed=int(c))
                          for k,(v,t,c) in zip(('three','mean','downside'),total.tolist())})


if __name__=='__main__':
    import cupy as cp
    print(json.dumps(run(cp),allow_nan=False))
