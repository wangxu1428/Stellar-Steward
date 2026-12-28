"""Offline training split only. Mine paired trajectory preferences with success first."""
from pathlib import Path
import argparse
import json
import numpy as np

from .risk36 import finish
from .trace36 import letters,rule_path,subset
from . import tools32 as e

sim = e.sim


def swap_paths(history):
    """Only exchange two staffing decisions. Cards and total staffing budgets stay fixed."""
    yield history.copy()
    for i in range(len(history)):
        for j in range(i+1,len(history)):
            alt = history.copy()
            diff = (alt[i]^alt[j])&1
            alt[i] ^= diff
            alt[j] ^= diff
            yield alt


def choose(times):
    """times[variant,shock,episode]. A missed goal is 241. Avoid any scenario regression."""
    if (times.ndim!=3 or times.dtype.kind not in "iu" or np.any(times<1) or np.any(times>241)):
        raise ValueError("invalid finish matrix")
    ok = times<=240
    safe = np.all(~ok[:1] | (ok & (times<=times[:1])),axis=1)
    safe &= ok[:,0]
    # A single extra pass dominates all speed gains across the suite.
    priority = (times.shape[1]*241+1)*ok.sum(1)-times.sum(1)
    selected = np.where(safe,priority,-1_000_000).argmax(0)
    selected[~safe.any(0)] = 0
    return selected


def mine(fit,n=256,seed=361901):
    case = sim.prepare(fit["fit"],n,seed,False)
    base = rule_path(case)
    ids = np.flatnonzero(sim.score(e.replay(case,base)))
    if not len(ids):
        return [],dict(screened=n,passed=0,improved=0)
    small = subset(case,ids)
    paths = np.stack(list(swap_paths(base[:,ids])),1)
    nstep,nvar,width = paths.shape
    s,t,ts = e.repeat(small,nvar)
    batch = paths.transpose(0,2,1).reshape(nstep,-1)
    def duration(tape):
        return finish((s,tape,ts),batch).reshape(width,nvar).T
    times = np.stack([duration(alt) for alt in
                      (t,t._replace(duration=t.duration+6),t._replace(demand=t.demand+3))],1)
    selected = choose(times)
    orig = times[0,0]
    final = times[selected,0,np.arange(width)]
    if not np.all((orig<=240)&(final<=orig)):
        raise AssertionError("primary regression")
    hold = duration(t._replace(onset=t.onset-6,duration=t.duration+3,demand=t.demand+1))
    old, new = hold[0],hold[selected,np.arange(width)]
    pairs = []
    for j,row in enumerate(ids):
        if not selected[j] or final[j]>=orig[j]:
            continue
        old_path,new_path = paths[:,0,j],paths[:,selected[j],j]
        i = int(np.flatnonzero(old_path!=new_path)[0])
        state,tape,steps = subset(case,[row])
        for k,month in enumerate(steps[:i]):
            v = sim.see(state,tape,k,month)
            state = e.dispatch(v,old_path[k:k+1],steps[k+1]-month,tape)
        obs = sim.see(state,tape,i,steps[i])
        # Only the prefix and the causal view are features. Targets are full continuations.
        pairs.append(dict(seed=seed,row=int(row),window=i,observation=e.observe(obs)[0],
                          preferred=letters(new_path[i:]),reference=letters(old_path[i:]),
                          finish=[int(final[j]),int(orig[j])],
                          checks=times[[selected[j],0],:,j].tolist()))
    return pairs,dict(screened=n,passed=len(ids),improved=len(pairs),
                      months_saved=int((orig-final).sum()),
                      unseen_gained=int(((new<=240)&(old>240)).sum()),
                      unseen_lost=int(((old<=240)&(new>240)).sum()),
                      unseen_slower=int(((old<=240)&(new<=240)&(new>old)).sum()))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("fit",type=Path)
    parser.add_argument("out",type=Path)
    a=parser.parse_args()
    rows,result=mine(json.loads(a.fit.read_bytes()))
    with a.out.open("x",encoding="utf8") as stream:
        for row in rows:
            print(json.dumps(row),file=stream)
    print(json.dumps(result))
