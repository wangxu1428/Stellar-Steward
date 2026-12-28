"""Exact GPU campaign rollout with sparse validation, never sparse training.

Example: python -B -m research.campaign19 --verify --rounds 6
No application model, personal data, game installation or network required.
"""
import argparse
import json
from statistics import median
from time import perf_counter
import numpy as np
if __package__:
    from . import speed19 as engine
else:
    import speed19 as engine

FULL=('selected','dedup','precompute','division','lossless','specialize')


def summarize(cp,result,batch=1024):
    picks,mean,low,_,_=result
    if not cp.isfinite(mean).all() or not cp.isfinite(low).all():
        raise ArithmeticError('Selected an illegal action')
    # Keep the original batch order for report totals as well as decisions.
    total=cp.zeros((3,3),dtype=cp.float64)
    for i in range(0,len(mean),batch):
        p=picks[i:i+batch]
        total+=cp.stack((mean[i:i+batch].sum(0),low[i:i+batch].sum(0),
                         (p!=p[:,0,None]).sum(0)),axis=1)
    return {name:dict(mean=m/len(mean),low_decile=t/len(mean),changed=int(d))
            for name,(m,t,d) in zip(('three','mean','downside'),total.tolist())}


def run(cp,count=65536,draws=128,seed=18765,batch=1024):
    if min(count,batch)<=0 or count%batch or draws<10:
        raise ValueError('Incomplete batch or too few shocks')
    x=engine.war.war17.sample(cp,count,seed,shift=True)[0]
    elapsed,results=engine.trial(cp,x,seed,FULL,draws,batch)
    return dict(seed=seed,openings=count,draws=draws,paths=count*draws*2,
                seconds=elapsed,policies=summarize(cp,results,batch))


def verify(cp,rounds=6,n=65536):
    if rounds<2 or n<=0 or n%1024:
        raise ValueError('Incomplete paired trial')
    free,total=cp.cuda.runtime.memGetInfo()
    if free<5*1024**3:
        raise RuntimeError('Insufficient unused memory')
    rows=[]
    warm=engine.war.war17.sample(cp,1024,21000,shift=True)[0]
    for options in ((),FULL):
        engine.trial(cp,warm,21000,options)
    # Fresh paired tests. Both orders appear equally often for even round counts.
    variants={'baseline':(),'optimized':FULL}
    for r in range(rounds):
        seed=18765+r*10
        x=engine.war.war17.sample(cp,n,seed,shift=True)[0]
        ordered=list(variants)
        if r%2:
            ordered.reverse()
        times={}
        results={}
        for label in ordered:
            times[label],results[label]=engine.trial(cp,x,seed,variants[label])
        changes=engine.compare(cp,results['baseline'],results['optimized'])
        if any(changes):
            raise ArithmeticError((seed,changes))
        rows.append(dict(seed=seed,seconds=times,differences=changes,
                         policies=summarize(cp,results['optimized'])))
    rates={key:n*256/median(r['seconds'][key] for r in rows) for key in variants}
    cp.cuda.get_current_stream().synchronize()
    start=perf_counter()
    for r in range(12):
        run(cp,count=n,seed=18765+r*10)
    cp.cuda.get_current_stream().synchronize()
    duration=perf_counter()-start
    return dict(device=cp.cuda.runtime.getDeviceProperties(0)['name'].decode(),paths=n*256,
                rows=rows,median_paths_s=rates,continuous=dict(seconds=duration,paths=n*256*12,
                paths_s=n*256*12/duration),pool_bytes=cp.get_default_memory_pool().total_bytes())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify',action='store_true')
    parser.add_argument('--rounds',type=int,default=6)
    args=parser.parse_args()
    import cupy as cp
    print(json.dumps(verify(cp,args.rounds) if args.verify else run(cp),allow_nan=False))
