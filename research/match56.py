"""Evaluate independent event evidence against a frozen ledger, never as forecast inputs."""
from pathlib import Path
import hashlib
import lzma
import numpy as np
import torch
from .cost55 import components,inputs,analyze
from .frozen55 import baseline
from .joint54 import KEYS, S, bound, metrics

OLD='208d1e7d218377912c32918d9b95383a979144cc9aea0c76956794c40b3da12c'


def amounts(income):
    """Four material-reward candidates in this version. Prices in 1/100000."""
    n=income.new_tensor([6,12,18,24])
    lo=income.new_tensor([100,150,250,350])
    hi=income.new_tensor([1000,2000,5000,10000])
    scale=(income[...,None]*n+S//2)//S
    return torch.maximum(lo,torch.minimum(hi,scale))*S


def traces(path,device):
    values=np.frombuffer(lzma.decompress((path/'traces.xz').read_bytes()),dtype='<i8')
    return torch.tensor(values.reshape(12,3,11,240).transpose(1,3,2,0).copy(),device=device)


def compare(path,device='cuda'):
    data=inputs(path,device)
    report,prior=analyze(data,True)
    if hashlib.sha256(prior.tobytes()).hexdigest()!=OLD:
        raise ValueError('not the accepted 55 accounting cohort')
    a,v,p,z,o,interrupt,recruits,pairs,hook=data
    err,gross,valid,target=baseline(a,v,p)
    orb,moves,_,trad,hire,_=components(z,o,interrupt,recruits,pairs,hook)
    proposal=gross-orb-moves-trad-hire
    before=target-bound(proposal,KEYS)
    evidence=traces(path,device)
    prior_bad=(err[...,:2].abs()>S)&valid[...,:2]
    cohort=prior_bad&(before[...,:2].abs()>S)
    if int(cohort.sum())!=206:
        raise ValueError('wrong unresolved cases')
    variants={}
    for name,col in [('none',None),('front',3),('queued',2),('asset',1),('early',0)]:
        simulated=proposal.clone()
        if col is not None:
            simulated[...,1]+=evidence[...,col]
        gap=(target-bound(simulated,KEYS))[...,:2]
        old=before[...,:2]
        changed=(gap!=old)&valid[...,:2]
        variants[name]=dict(count=int(changed.sum()),exact=int(((gap==0)&changed).sum()),
                            new=int(((gap.abs()>S)&(old.abs()<=S)&changed).sum()),
                            worse=int(((gap.abs()>old.abs())&changed).sum()),
                            cohort_left=int(((gap.abs()>S)&cohort).sum()),
                            totals=metrics(gap,valid[...,:2]))
    # Carry the originally observed queue and material evidence forward together.
    candidate=proposal.clone()
    candidate[...,1]+=evidence[...,2]
    gap=(target-bound(candidate,KEYS))[...,:2]
    lone=(evidence[...,5]==1)&(evidence[...,4]==1)
    ops=(evidence[...,6]==1)&(evidence[...,7]==1)
    # Compare both time conventions. Presence of a matching branch is not proof
    # of the RNG choice and does not authorize a credit in the primary ledger.
    counts={}
    both=[]
    for k,off in [('lagged',8),('current',10)]:
        rates=amounts(evidence[...,off:off+2])
        def matches(x):
            return rates==x[...,None]
        match=matches(gap)&lone[...,None,None]
        both.append(match)
        def shifted(n):
            if n<0:
                return int((matches(torch.roll(gap,-n,dims=1))&lone[...,None,None])[:,-n:].any(-1).sum())
            return int((matches(torch.roll(gap,-n,dims=1))&lone[...,None,None])[:,:-n].any(-1).sum())
        counts[k]=dict(events=int(lone.sum()),exact=int(match.any(-1).sum()),
                       within=int((((rates-gap[...,None]).abs()<=S)&lone[...,None,None]).any(-1).sum()),
                       minus_one=shifted(-1),plus_one=shifted(1),
                       unique=int((match.sum(-1)==1).sum()),
                       by_material=match.any(-1).sum((0,1,2)).tolist())
    spy_cost=(6*evidence[...,8]).clamp(300*S,600*S)
    effect=ops&(gap[...,0]==-spy_cost)
    counts['operation']=dict(trigger=int(ops.sum()),compatible=int(effect.sum()),
                             no_change=int((ops&(gap[...,0]==0)).sum()))
    found=both[0].any(-1)
    spy=torch.zeros_like(found)
    spy[...,0]=effect
    unresolved=(gap.abs()>S)&~found&~spy
    support={'queue':int(((gap.abs()<=S)&cohort).sum()),
             'lump':int((found&cohort).sum()),'operation':int((spy&cohort).sum()),
             'unclassified':int((unresolved&cohort).sum())}
    index=cohort.nonzero()
    a1,t,j,k=index.unbind(-1)
    def take(x):
        return x[a1,t,j]
    rows=torch.cat([index,before[...,:2][cohort][:,None],take(evidence),gap[cohort][:,None],
                    both[0][cohort].long(),both[1][cohort].long(),spy[cohort][:,None].long()],1)
    return dict(variants=variants,events=counts,support=support,
                unchanged_control=report['costs'],rows=rows.tolist())
