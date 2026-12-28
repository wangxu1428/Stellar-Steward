"""Standalone eight-worker research inference test. Uses no game data.

Export a rank17 model as JSON via export() on the trainer. The validator
requires only Python's standard library. Test with shorter strategic horizons
and no completion reward for research that misses the deadline.
"""
import itertools
import json
import math
import operator
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path


def export(npz):
    import numpy as np
    with np.load(npz,allow_pickle=False) as a:
        if a['domain'].item()!='research_pair':
            raise ValueError('Wrong domain')
        return {k:a[k].T.tolist() for k in ('mean','std','w1','b1','w2','b2','w3','b3')}


def compare(p,a,b):
    x=a+b+[v-u for v,u in zip(a,b)]
    h=[(v-m)/s for v,m,s in zip(x,p['mean'],p['std'],strict=True)]
    for i in '12':
        h=[max(0,bias+sum(map(operator.mul,w,h)))
           for w,bias in zip(p['w'+i],p['b'+i],strict=True)]
    left,right=[b+sum(map(operator.mul,w,h)) for w,b in zip(p['w3'],p['b3'],strict=True)]
    return left-right


def choose(p,features):
    if not features:
        raise ValueError('Empty hand')
    votes=dict.fromkeys(features,0)
    for i,j in itertools.combinations(features,2):
        a,b=features[i],features[j]
        margin=compare(p,a,b)-compare(p,b,a)
        win=int(margin>0)-int(margin<0)
        votes[i]+=win
        votes[j]-=win
    return max(sorted(votes),key=votes.get)


def shard(job):
    p,seed,n=job
    rng=random.Random(seed)
    improved=worse=optimal=heuristic=unfinishable=0
    total=0.
    for _ in range(n):
        horizon=rng.uniform(8,65)
        empire=rng.uniform(1,3.4)
        speeds=[rng.uniform(45,280) for _ in range(3)]
        features,rewards,rules={},{},{}
        for i,area in enumerate((2,0,1,1,2,0)):
            if rng.random()<.22 and i:
                continue
            duration=rng.uniform(650,4200)*empire/speeds[area]
            remaining=max(0,horizon-duration)
            w=rng.lognormvariate(0,.7)
            chance=rng.betavariate(3,3)*w/(1+w)
            urgency=rng.random()
            unlock=rng.uniform(6,70)
            rate=rng.uniform(1,9)
            cost=duration*(.42+.18*urgency)
            features[i]=[math.log1p(duration),duration/horizon,chance,urgency,
                         math.log1p(unlock*chance),math.log1p(rate*remaining*chance),1.]
            bonus=unlock if duration<=horizon else 0
            rewards[i]=chance*(bonus*(.55+.9*urgency)+rate*remaining*(.45+.55*urgency))-cost
            rules[i]=chance*(bonus+.55*rate*remaining)/(1+min(horizon,duration)/horizon)-cost
        unfinishable+=all(f[1]>1 for f in features.values())
        picked=choose(p,features)
        base=max(rules,key=rules.get)
        gain=rewards[picked]-rewards[base]
        total+=gain
        improved+=gain>0
        worse+=gain<0
        optimal+=rewards[picked]==max(rewards.values())
        heuristic+=rewards[base]==max(rewards.values())
    return (n,improved,worse,optimal,heuristic,unfinishable,total)


def run(p,workers=8,shards=64,size=512):
    start=time.perf_counter()
    with ProcessPoolExecutor(workers) as pool:
        totals=tuple(map(sum,zip(*pool.map(shard,((p,540171+i,size) for i in range(shards))))))
    n,wins,losses,best,base,late,total=totals
    return dict(count=n,workers=workers,wins=wins,losses=losses,optimal=best,baseline_optimal=base,
                no_completion_possible=late,mean_gain=total/n,seconds=time.perf_counter()-start)


if __name__=='__main__':
    print(json.dumps(run(json.loads(Path(sys.argv[1]).read_text())),allow_nan=False))
