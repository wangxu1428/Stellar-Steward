"""Hold a day-zero economic projection against the sealed real-game trajectory.

The opening is the only input to the simulator. No future war or colony data
enters the simulation. These are physical error measures, not treatment effects.
"""
from . import sandbox25 as s, actual24
from lab.paired18 import SCIENCE
from .invest25 import JOBS
import numpy as np

GOODS=('minerals','energy','consumer_goods','alloys')


def opening(row):
    sites=row['jobs']['planets'] or []
    colonies=[p for p in sites if p['planet_id'] is not None]
    src=max(colonies,key=actual24.supply,default=None)
    spare=actual24.supply(src) if src else 0
    slots=0
    for p in colonies:
        for i,jobs in enumerate(JOBS.values()):
            roles=p['by_kind'] or {}
            if any((roles.get(j,{}).get('vacancy_upper') or 0)>=100 for j in jobs):
                slots|=1<<(2*i+int(p!=src))
    stock=[round(row['stock'].get(k,0)) for k in GOODS]
    rates=[round(row['net'].get(k,0)) for k in GOODS]
    science=round(sum(row['net'].get(k,0) for k in SCIENCE))
    return [*stock,spare,slots,*rates[:3],science,row['investment']['empire_size'],240,0,rates[3]]


def evaluate(data,policy):
    months=data['months']
    if len(months)!=241 or months[0]['date']!='2200.01.01' or months[-1]['date']!='2220.01.01':
        raise ValueError('Incomplete horizon')
    ids=sorted(months[0]['rows'])
    features=[opening(months[0]['rows'][cid]) for cid in ids]
    if any(x<0 or x>100000 for row in features for x in row):
        raise ValueError('Unsupported opening')
    traces=[]
    for row in features:
        steps=[]
        s.simulate(np.asarray(row,dtype=np.int32)[:,None],240,policy,steps)
        traces.append(steps)
    metrics={}
    for t in (1,12,60,120,240):
        scores={}
        for name,col in [(k,j) for j,k in enumerate(GOODS)]+[('science',18)]:
            estimates=[run[t-1][1][col] for run in traces]
            if name=='science':
                measured=[sum(m['rows'][cid]['net'].get(k,0) for m in months[1:t+1]
                              for k in SCIENCE) for cid in ids]
            else:
                measured=[months[t]['rows'][cid]['stock'].get(name,0) for cid in ids]
            error=np.asarray(estimates)-measured
            scores[name]=dict(projected=sum(estimates),actual=sum(measured),
                              mae=float(np.abs(error).mean()),
                              wape=float(np.abs(error).sum()/np.abs(measured).sum())
                                   if np.abs(measured).sum() else None)
        metrics[t]=scores
    return metrics
