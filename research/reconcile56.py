"""Re-audit month entries, separating explicit cash, structural inference and event alternatives."""
from hashlib import sha256
from pathlib import Path
import lzma
import numpy as np
import torch
from .match56 import OLD,amounts,traces
from .cost55 import analyze,components,inputs
from .frozen55 import baseline
from .joint54 import S,KEYS,bound,metrics


def load_extra(path,device):
    def field(name,n):
        blob=lzma.decompress((path/(name+'.xz')).read_bytes())
        return torch.tensor(np.frombuffer(blob,dtype='<i8').reshape(n,3,11,240)
                            .transpose(1,3,2,0).copy(),device=device)
    return traces(path,device),field('scope',9),field('settled',5)


def ownership(z,scope,settled,use_change):
    # Use legal ownership for resettlement. Controller records are kept for the audit.
    rebuilt=z.clone()
    amounts0=scope[...,:2]
    if use_change:
        good=(settled[...,0]>0)&(amounts0[...,0]==amounts0[...,1])
        amounts0=torch.where(good[...,None],settled[...,0,None],amounts0)
    rebuilt[:,1:,:,24:26]=amounts0
    return rebuilt


def candidates(scope,settled,evidence,rates):
    # Not a forecast. The opening month's PRIOR income, not the target closing
    # balance, fixes the list of alternative amounts.
    first=(scope[...,4]==1)[...,None] & (settled[...,1:3]==1)
    payout=amounts(rates)
    anomaly=(scope[...,6]==1)[...,None,None].expand_as(payout)
    options=torch.where(anomaly,payout,0)
    colony=torch.where(first,payout[...,0],0)
    operation=torch.zeros_like(colony)
    loss=-(6*evidence[...,8]).clamp(min=300*S,max=600*S)
    operation[...,0]=torch.where((evidence[...,6]==1)&(evidence[...,7]==1),loss,0)
    return torch.cat([options,colony[...,None],operation[...,None]],-1)


def match(cash,offers):
    return (offers!=0)&(cash[...,None]==offers)


def audit(path,device='cuda'):
    data=inputs(path,device)
    _,rows=analyze(data,True)
    if sha256(rows.tobytes()).hexdigest()!=OLD:
        raise ValueError('55 raw rows failed digest')
    a,v,p,z,o,interrupt,recruits,pairs,hook=data
    e,scope,paid=load_extra(path,device)
    err,gross,valid,target=baseline(a,v,p)
    def bills(r,links):
        q,m,_,t,h,_=components(r,o,interrupt,recruits,links,hook)
        return q+m+t+h
    old=gross-bills(z,pairs)
    original=target-bound(old,KEYS)
    keep=valid[...,:2]&(err[...,:2].abs()>S)&(original[...,:2].abs()>S)
    if int(keep.sum())!=206:
        raise ValueError('cohort size')
    links=torch.zeros_like(pairs)
    revised=gross-bills(ownership(z,scope,paid,False),links)
    alt=gross-bills(ownership(z,scope,paid,True),links)
    # The payment field in an active terraforming process is separate from construction.
    durable=revised.clone()
    durable[...,:2]-=paid[...,3:5]
    corrected=alt.clone()
    corrected[...,:2]-=paid[...,3:5]
    if (scope[...,0]!=scope[...,1]).any():
        raise ValueError('transfers still unbalanced under ownership')
    shared=(scope[...,6]>0)&(e[...,5]>0)
    if not torch.equal(scope[...,7:9][shared],e[...,8:10][shared]):
        raise ValueError('event rates disagree')
    refund=e[...,2]+scope[...,2]+scope[...,3]
    # Require unchanged local asset count, or a documented controller switch / evasion.
    # Compare refund and no-refund hypotheses without choosing per observed discrepancy.
    def plus(b):
        x=b.clone()
        x[...,1]+=refund
        return x
    base=plus(durable)
    scenario=plus(corrected)
    variants={}
    for name,b in [('55',old),('owner',revised),('paid',durable),('growth',corrected),
                   ('structural',base),('structural_growth',scenario)]:
        x=target-bound(b,KEYS)
        block=x[...,:2]
        oldbad=(original[...,:2].abs()>S)&valid[...,:2]
        bad=(block.abs()>S)&valid[...,:2]
        variants[name]=dict(cohort_left=int((keep&bad).sum()),extra=int((bad&~oldbad).sum()),
                            degraded=int(((block.abs()>original[...,:2].abs())&valid[...,:2]).sum()),
                            main=metrics(block,valid[...,:2]),all=metrics(x,valid),
                            unity=metrics(x[...,7],valid[...,7]))
    offers=candidates(scope,paid,e,scope[...,7:9])
    # A windfall can precede spending. Do not clip the pre-reward ledger to zero.
    def raw(b):
        return (target-b)[...,:2]
    def score(b):
        outcomes=raw(b)
        triggered=match(outcomes,offers)
        remaining=(target-bound(b,KEYS))[...,:2]
        return dict(matches=int((keep&triggered.any(-1)).sum()),
                    trigger_counts=triggered[keep].sum(0).tolist(),
                    ambiguous=int((triggered[keep].sum(-1)>1).sum()),
                    unsupported=int((keep&~triggered.any(-1)&(remaining.abs()>S)).sum()),
                    loss_control=int((((outcomes[...,0]==0)&(offers[...,0,5]<0))).sum()),
                    negative_controls=[int(match(outcomes[:,1:],offers[:,:-1]).any(-1).sum()),
                                       int(match(outcomes[:,:-1],offers[:,1:]).any(-1).sum())])
    groups={'structural':score(base),'structural_growth':score(scenario)}
    i,t,j,k=keep.nonzero().unbind(-1)
    def select(x):
        return x[i,t,j,k]
    def part(x):
        return x[i,t,j]
    value=raw(scenario)
    supported=match(value,offers)
    direct=target-bound(corrected,KEYS)
    remain=target-bound(scenario,KEYS)
    details=torch.cat([keep.nonzero(),select(original)[:,None],select(direct)[:,None],
                       part(e[...,2:3]),part(scope[...,2:4]),part(paid[...,3:5]),
                       select(remain)[:,None],select(value)[:,None],select(offers),select(supported).long(),
                       part(scope[...,:2]),part(paid[...,0:1]),part(scope[...,4:7])],-1)
    return dict(variants=variants,alternatives=groups,rows=details.tolist(),
                owner=dict(split_in_controller=int((z[:,1:,:,24]!=z[:,1:,:,25]).sum()),
                           split_in_owner=int((scope[...,0]!=scope[...,1]).sum()),
                           changes=int(((paid[...,0]>0)&(paid[...,0]!=scope[...,0])).sum())),
                events=dict(occupation=int((scope[...,2]>0).sum()),evade=int((scope[...,3]>0).sum()),
                            terraform=int((paid[...,3]>0).sum()),first=int(scope[...,4].sum()),
                            award=int(scope[...,6].sum())))
