"""Forensic follow-up on six counterexamples. Never an independent success metric."""
import json
import numpy as np
import torch
from .cost55 import relocation,witnessed
from .control56 import DIGESTS,crosscheck
from .reconcile56 import candidates,match
from .score56 import unpack
from .joint54 import S,metrics
from .settle56 import evidence
from .production56 import inputs
from .industrial56 import start


def alternatives(offers,opening,limits,volume):
    # Two independent triggers can fire in one month. A payment received before
    # a sale can also hit the resource limit. Preserve each alternative explicitly.
    joint=(offers[...,:4]>0)&(offers[...,4:5]>0)
    together=torch.where(joint,offers[...,:4]+offers[...,4:5],0)
    room=(limits-opening).clamp_min(0)
    clipped=torch.where(((volume<0)&(room>0))[...,None]&(offers>room[...,None]),
                         room[...,None],0)
    return torch.cat((offers,together,clipped),-1)


def structure(path,device):
    data=np.stack([unpack(path,k+'_evidence',(1,240,11,35),v)[0] for k,v in DIGESTS.items()])
    x=torch.as_tensor(data,device=device)
    ext=evidence(path,device)[0][3:]
    opening=json.loads((path/'initial.json').read_bytes())
    entry=start(path,'main')
    if entry['source']!=opening['seed']:
        raise ValueError('opening mismatch')
    b=inputs(entry['empires'],device)
    bonus=b.bonus
    base=torch.tensor(opening['opening'],device=device)
    fee=(100+base[:,2]-100*bonus).clamp_min(10)*(S//100)
    limit=b.limit[:,:2]
    start_at=x[...,[0,6]]
    next_at=x[...,[1,7]]
    hook=x[...,27:30]
    exempt=x[...,26]
    day,de,du=hook.unbind(-1)
    count,nominal=ext[...,3:5].unbind(-1)
    confirmed=((day>1)&(count>0)&(count<=100)&(nominal==x[...,14])&
               (de==fee*count)&torch.where(exempt>0,du==0,10*du==de))
    ordinary=torch.where(x[...,23]>0,x[...,23],x[...,14])
    qty=torch.where(confirmed,count,ordinary)
    debit,unity,ok=relocation(qty,qty,(day>0).long(),1-bonus,base[:,2],exempt)
    debit,_,_=witnessed(debit,unity,ok,fee,exempt,hook)
    if not torch.equal(x[...,17],ext[...,2]):
        raise ValueError('orbital overlap')
    # Only add returns from disappearing, unstarted orders without a new
    # facility on the target body, for a vessel that still exists.
    fallback=(ext[...,0]+ext[...,1])*(ext[...,10]==0)
    returned=x[...,30]+x[...,16]+x[...,17]+fallback
    raw=start_at+x[...,[2,8]]+x[...,12:14]-x[...,[3,9]]-x[...,[4,10]]-x[...,[5,11]]
    raw[...,0]-=debit
    raw[...,1]+=returned
    return raw,next_at,start_at,limit,x,ext,confirmed,ordinary,count,nominal,fallback


def audit(path,device='cuda'):
    original=crosscheck(path,device)
    raw,next_at,start_at,limit,x,ext,confirmed,ordinary,count,nominal,fallback=structure(path,device)
    balance=next_at-raw
    err=next_at-raw.clamp_min(0)
    above=err.abs()>S
    observations=torch.zeros_like(x[...,:10])
    observations[...,6:10]=x[...,31:35]
    early=x[...,14:23]
    offers=candidates(early,x[...,23:26],observations,early[...,7:9])
    possible=alternatives(offers,start_at,limit,x[...,12:14])
    hits=match(balance,possible)
    any_hit=hits.any(-1)
    unsupported=above&~any_hit
    info=[]
    for row in original['unmatched_rows']:
        arm,t,j,k=row[:4]
        mask=hits[arm,t,j,k]
        info.append(dict(case=row,derived=int(count[arm,t,j]),nominal=int(nominal[arm,t,j]),
                         confirmed=bool(confirmed[arm,t,j]),alternative=mask.nonzero().flatten().tolist(),
                         after=int(err[arm,t,j,k]),returned=ext[arm,t,j,:3].tolist()))
    return dict(residuals=info,unexplained=int(unsupported.sum()),
                large=int(above.sum()),matching=int((above&any_hit).sum()),
                multihit=int(((hits.sum(-1)>1)&above).sum()),
                support=int((confirmed&(ordinary!=count)).sum()),
                further_returns=int((fallback>0).sum()),
                shifted=[int((match(balance[:,1:],possible[:,:-1]).any(-1)&above[:,1:]).sum()),
                         int((match(balance[:,:-1],possible[:,1:]).any(-1)&above[:,:-1]).sum())],
                all=metrics(err,start_at>=0))
