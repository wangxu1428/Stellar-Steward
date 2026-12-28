"""Bounded CUDA check of the twenty-year scenario against a monthly ledger.

The independent ledger uses absolute activation dates, cumulative sums and
historical minimum balances. It checks the simulator, not Stellaris itself.
"""
import json
import time

import numpy as np
if __package__:
    from . import dynamic28 as d
else:
    import dynamic28 as d


def exercise(torch, gap, n, seed, stress):
    fit=dict(offers={"0":1,"3":1,"31":2,"12":1},changes=5,war_span=[35],
             gross_use=45,alloy=28,science=126,gap=gap)
    s,t,ts=d.prepare(fit,n,seed,stress)
    rng=np.random.default_rng(seed+1)
    initial=s
    jobs=[]
    technologies=[]
    records=[]
    for i,m in enumerate(ts):
        v=d.see(s,t,i,m)
        order=rng.integers(4,size=n)
        jobs.append(order%2)
        chosen=d.pick(v,order)
        if ((chosen & ~v.cards)!=0).any() or ((chosen==0)!=(v.cards==0)).any():
            raise AssertionError("illegal offer")
        technologies.append(chosen)
        s=d.advance(v,order,(ts+(240,))[i+1]-m,t)
        records.append([s.alloy,s.research,s.short,s.forge,s.lab])
    def gpu(x):
        return torch.as_tensor(np.asarray(x),device="cuda",dtype=torch.int64)
    jobs=gpu(jobs)
    tech=gpu(technologies)
    rate=torch.zeros((2,241,n),device="cuda",dtype=torch.int64)
    rate[0,0]=gpu(initial.forge)
    rate[1,0]=gpu(initial.lab)
    start=[m+12 for m in ts if m+12<=240]
    rate[0,start]+=3*jobs[:len(start)]
    rate[1,start]+=4*(1-jobs[:len(start)])
    ends=ts[1:]+(240,)
    rate[0,list(ends)]+=2*(tech==4)+(tech==8)+4*(tech==16)
    rate[1,list(ends)]+=5*(tech==1)+7*(tech==2)
    forge,lab=rate.cumsum(1)
    months=torch.arange(240,device="cuda")[:,None]
    active=(months>=gpu(t.onset))&(months<gpu(t.onset+t.duration))
    raw=gpu(initial.alloy)+(forge[:-1]-active*gpu(t.demand)).cumsum(0)
    short=(-raw.cummin(0).values).clamp_min(0)
    research=gpu(initial.research)+lab[:-1].cumsum(0)
    idx=gpu(ends)
    actual=torch.stack([(raw+short)[idx-1],research[idx-1],short[idx-1],forge[idx],lab[idx]],1)
    delta=(actual-gpu(records)).abs()
    return dict(gap=gap,stress=stress,seed=seed,runs=n,months=240*n,
                checks=delta.numel(),max_error=int(delta.max()),mismatches=int((delta!=0).sum()))


def main():
    import torch
    if "A100" not in torch.cuda.get_device_name():
        raise RuntimeError("Expected A100")
    torch.cuda.set_per_process_memory_fraction(.025)
    started=time.monotonic()
    results=[]
    with torch.inference_mode():
        for i,gap in enumerate((6,22,21,1,5,11,12,13,60)):
            for stress in (False,True):
                results.append(exercise(torch,gap,4096,407000+10*i+int(stress),stress))
    report=dict(device=torch.cuda.get_device_name(),seconds=time.monotonic()-started,
                peak_allocated=torch.cuda.max_memory_allocated(),results=results)
    print(json.dumps(report))
    if any(r["mismatches"] for r in results):
        raise SystemExit(2)


if __name__=="__main__":
    main()
