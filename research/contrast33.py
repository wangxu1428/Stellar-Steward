"""Quarantine weak expert priors and probe distinct search-only successes."""
from pathlib import Path
import json
import numpy as np
from . import search33 as planner
e=planner.e
sim=e.sim


def tie(v,kind):
    # Use only for near-equal branches. Both scenarios are synthetic proxies.
    # These priorities are hypotheses from strategy writeups, not recorded moves.
    a,r=sim.gaps(v)
    if kind=='defense':
        urgent=(v.war>v.forge)&(v.alloy<(v.war-v.forge)*v.left)
        signal=np.where(urgent,1.,0.)
    elif kind=='science':
        signal=-1.*((r>0)&(v.war==0))
    elif kind=='gap':
        signal=np.sign(4*a-3*r)
    else:
        raise ValueError(kind)
    return 1e-7*signal[:,None]*(np.arange(12)%2)


def play(case,fit,rollouts,seed,kind):
    s,tape,times=case
    h=[]
    for i,tm in enumerate(times):
        v=sim.see(s,tape,i,tm)
        a=planner.decide(v,i,times,fit,rollouts,seed,
                         None if kind=='none' else lambda x:tie(x,kind))
        s=e.dispatch(v,a,(times+(240,))[i+1]-tm,tape)
        h.append(a)
    return s,np.stack(h)


def run(fit,root):
    summary={}
    for hard,domain in enumerate(('fit','test')):
        rows=[]
        for j in range(3):
            key=339500+100*hard+j
            case=sim.prepare(fit[domain],192,key,bool(hard))
            checks=e.grade(case)
            union=np.logical_or.reduce([sim.score(x) for x in checks.values()])
            row={k:int(sim.score(x).sum()) for k,x in checks.items()}
            row.update(n=192,seed=key)
            data={}
            for kind in ['none','defense','science','gap']:
                s,act=play(case,fit['fit'],32,341000+j,kind)
                won=sim.score(s)
                new=won&~union
                paired,_=e.ablate(case,act,won)
                data[kind]=act
                row[kind]=dict(success=int(won.sum()),unique=int(new.sum()),
                               both=int((paired&new).sum()),rows=np.flatnonzero(new).tolist())
            np.savez_compressed(Path(root)/f'search-{key}.npz',**data)
            rows.append(row)
        summary[domain]=rows
    (Path(root)/'contrast.json').write_text(json.dumps(summary,indent=2))
    return summary
