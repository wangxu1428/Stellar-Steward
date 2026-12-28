"""Observable model-predictive control. Independent hidden futures, no lookup of test tapes."""
import numpy as np
from . import tools32 as e
sim=e.sim


def decide(v,i,times,fit,draws,seed,prior=None):
    n=len(v.alloy)
    rng=np.random.default_rng(seed+i)
    idx=np.repeat(np.arange(n),draws)
    # Construct a new tape. Nothing from the held-out continuation is accepted.
    offers={int(k):x for k,x in fit['offers'].items()}
    keys=sorted(offers)
    cards=rng.choice(keys,(len(times),len(idx)),p=np.array([offers[k] for k in keys])/fit['changes'])
    span=int(np.median(fit['war_span']))
    now=times[i]
    active=v.war[idx]>0
    onset=np.where(active,now-v.age[idx],np.where(rng.random(len(idx))<.55,
                       rng.integers(max(48,now+1),max(183,now+2),len(idx)),999))
    duration=rng.integers(max(1,span-12),span+13,len(idx))
    duration=np.where(active,np.maximum(duration,1+v.age[idx]),duration)
    demand=np.where(active,v.war[idx],rng.integers(-7,8,len(idx))+round(fit['gross_use']))
    ids,actions=np.nonzero(e.mask(v))
    pos=np.repeat(ids,draws)*draws+np.tile(np.arange(draws),len(ids))
    tape=sim.Tape(cards[:,pos],onset[pos],duration[pos],demand[pos])
    view=sim.View(v.left,*(x[idx[pos]] for x in v[1:]))
    for j in range(i,len(times)):
        m=(times+(240,))[j+1]-times[j]
        if i==j:
            s=e.dispatch(view,np.repeat(actions,draws),m,tape)
        else:
            view=sim.see(s,tape,j,times[j])
            s=sim.advance(view,sim.forecast(view),m,tape)
    value=sim.value(s).reshape(-1,draws).mean(1)
    q=np.full((n,12),-np.inf)
    q[ids,actions]=value
    if prior is not None:
        q+=prior(v)
    return q.argmax(1)


def project(case,fit,draws,seed):
    s,t,ts=case
    acts=[]
    for i,tm in enumerate(ts):
        v=sim.see(s,t,i,tm)
        a=decide(v,i,ts,fit,draws,seed)
        s=e.dispatch(v,a,(ts+(240,))[i+1]-tm,t)
        acts.append(a)
    return s,np.stack(acts)


def benchmark(fit,draws=8,n=48):
    rows=[]
    for hard,domain in enumerate(['fit','test']):
        for j in range(3):
            key=343810+hard*100+j
            case=sim.prepare(fit[domain],n,key,bool(hard))
            s,acts=project(case,fit['fit'],draws,734000+hard*100+j)
            ref=e.grade(case)
            won=sim.score(s)
            only=won&~np.logical_or.reduce([sim.score(x) for x in ref.values()])
            paired,_=e.ablate(case,acts,won)
            rows.append(dict(domain=domain,seed=key,draws=draws,n=n,
                rules={k:int(sim.score(x).sum()) for k,x in ref.items()},
                passed=int(won.sum()),unique=int(only.sum()),paired=int((only&paired).sum())))
    return rows
