"""CPU side experiment: retrieve a staffing swap from causal observations.

One fit seed supplies demonstrations, another supplies on-policy counterexamples.
Held-out tapes are never inserted into either memory. No LoRA weights are modified.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from . import sprint36 as s
from . import risk36 as r


def encode(strings):
    vals = [line.split() for line in strings]
    a = np.asarray([[float(x) for x in row[:9]] + [float(x) for x in row[9]]
                    for row in vals])
    return a / np.array([240,1000,30,120,45,35,3000,6500,500,1,1,1,1,1])


def library(pairs):
    table = {}
    for row in pairs:
        a,b = row["preferred"],row["reference"]
        diff = [i for i,(x,y) in enumerate(zip(a,b,strict=True)) if x!=y]
        if len(diff)!=2 or diff[0]!=0 or any(s.e.TOKENS.index(a[i])//2!=s.e.TOKENS.index(b[i])//2 for i in diff):
            raise ValueError("not a two-window staffing swap")
        data = table.setdefault((row["window"],s.e.TOKENS.index(b[0])%2),[])
        data.append((encode([row["observation"]])[0],diff[1]))
    if not table:
        raise ValueError("empty memory")
    return table


def rollout(case, bank, negatives):
    state,tape,times = case
    plan = np.full(len(state.alloy),-1,int)
    records = {}
    history = []
    for i,tm in enumerate(times):
        view = s.sim.see(state,tape,i,tm)
        orders = s.sim.forecast(view)
        cards = s.sim.pick(view,orders)
        jobs = orders%2
        for job in (0,1):
            group = (i,job)
            if group not in bank:
                continue
            ids = np.flatnonzero((plan<0)&(jobs==job))
            if not ids.size:
                continue
            obs = s.sim.View(view.left,*(a[ids] for a in view[1:]))
            x = encode(s.e.observe(obs))
            refs,steps = zip(*bank[group])
            dist = ((x[:,None]-np.asarray(refs)[None])**2).sum(2)
            pick = dist.argmin(1)
            d = dist.min(1)
            adopt = d<1
            if group in negatives:
                for neg in negatives[group]:
                    adopt &= d < ((x-neg)**2).sum(1)
            for j in np.flatnonzero(adopt):
                k = ids[j]
                end = i+steps[pick[j]]
                if end >= len(times):
                    continue
                records[k] = (group,x[j])
                jobs[k] = 1-job
                plan[k] = end
        # Only a causal forecast is available at the second window. Never use
        # the offline teacher's future card or future job as a policy input.
        for k in np.flatnonzero(plan==i):
            jobs[k] = records[k][0][1]
        a = np.searchsorted(s.e.BITS,cards)*2+jobs
        state = s.e.dispatch(view,a,(times+(240,))[i+1]-tm,tape)
        history.append(a)
    return r.finish(case,np.stack(history)),records


def results(new,base):
    both = (base<=240)&(new<=240)
    return dict(n=len(new),before=int((base<=240).sum()),after=int((new<=240).sum()),
                gained=int(((base>240)&(new<=240)).sum()),lost=int(((base<=240)&(new>240)).sum()),
                faster=int(((new<base)&both).sum()),slower=int(((new>base)&both).sum()),
                months_saved=int((base[both]-new[both]).sum()))


def experiment(fit, pairs, n=2048):
    if {row["seed"] for row in pairs}!={361901}:
        raise ValueError("expected independent training split")
    bank = library(pairs)
    train = s.sim.prepare(fit["fit"],n,361902,False)
    base = r.finish(train,s.rule_path(train))
    new,records = rollout(train,bank,{})
    neg = {}
    for k,(group,x) in records.items():
        if new[k]>base[k]:
            neg.setdefault(group,[]).append(x)
    report = dict(feedback=results(new,base),negatives=sum(map(len,neg.values())))
    for i,domain in enumerate(("fit","test")):
        case = s.sim.prepare(fit[domain],n,361951+i,bool(i))
        base = r.finish(case,s.rule_path(case))
        report[domain] = {name:results(rollout(case,bank,examples)[0],base)
                          for name,examples in [("teacher",{}),("feedback",neg)]}
    return report


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("fit",type=Path)
    p.add_argument("pairs",type=Path)
    a = p.parse_args()
    print(json.dumps(experiment(json.loads(a.fit.read_bytes()),
                     [json.loads(row) for row in a.pairs.read_bytes().splitlines()])))
