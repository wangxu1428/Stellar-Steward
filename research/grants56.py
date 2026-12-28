"""Independent anomaly counters and paired timers. No credit is identified by fitting a gap."""
import json
import torch
from .match56 import amounts
from .joint54 import S,KEYS
from .score56 import unpack
from .reconcile56 import audit as frozen_audit


def counters(root,device):
    m=json.loads((root/'tiers.json').read_bytes())
    if (m['digest']!='51092c8129b1144e9d6192457b4c710282953d2dd5e273717f24c2d3e089b794' or
            m['arms']!=['ga25an','ga25fr','ga25fg','ga25dr','ga25dg','ga25er'] or
            tuple(m['schools'])!=('energy','mineral','physics','society','engineering') or
            tuple(m['budget'][:8])!=KEYS):
        raise ValueError('unexpected ordering')
    return torch.as_tensor(unpack(root,'tiers',m['shape'],m['digest']),device=device)


def choices(x):
    count=x[...,:20].diff(dim=1).unflatten(-1,(5,4))
    if (count<0).any():
        raise ValueError('counter reset')
    before=x[:,:-1]
    now=x[:,1:]
    prior=before[...,31:42]
    scales=amounts(prior[...,:2])
    grants=(count[...,:2,:]*scales).sum(-1)
    days,sync,delayed,fresh=now[...,20:24].unbind(-1)
    # A second branch also creates the same modifier, but five days later.
    # Use actual timer ages, not the observed energy discrepancy.
    episode=(days>0)&(before[...,20]==0)
    immediate=episode&(sync==1)&(delayed==0)&(fresh==1)
    deferred=(days>0)&(sync==0)&(delayed==1)&(fresh==1)
    fee=torch.where(immediate,(6*prior[...,0]).clamp(300*S,600*S),0)
    first=(now[...,24]==1)&(before[...,24]==0)
    return count,grants,fee,first,prior,before[...,25:31],immediate,deferred


def scoped(x,stock,limit):
    # A separate sensitivity scenario places a receipt before spending.
    return torch.minimum(x,(limit-stock).clamp_min(0))


def check(root,device='cuda'):
    data=counters(root,device)
    counts,grants,fee,first,prior,ethics,sync,delay=choices(data)
    orig=frozen_audit(root,device)
    prior_rows=torch.tensor(orig['rows'],device=device)
    a,t,j,k=prior_rows[:,:4].T
    grant=grants[a,t,j,k]
    bound=prior_rows[:,12]
    cost=fee[a,t,j]*(k==0)
    matched_tier=counts[a,t,j,k,:]
    causes=prior_rows[:,19:25]
    label_event=causes[:,:4].any(1)
    label_fee=causes[:,5].bool()
    same_tier=(matched_tier==causes[:,:4]).all(1)
    validated=(same_tier&(grant==bound)&label_event)
    charged=((cost>0)&(-cost==bound)&label_fee)
    colony=first[a,t,j]&(ethics[a,t,j,k]==1)&(amounts(prior[a,t,j,k])[:,0]==bound)
    # These checks do not choose an event tier by what was paid. An ambiguous
    # reward or fee stays out of the supported count.
    near=[]
    for delta in (-1,1):
        visible=(t+delta>=0)&(t+delta<grants.shape[1])
        other=grants[a,(t+delta).clamp(0,grants.shape[1]-1),j,k]
        near.append(int((visible&label_event&(other==bound)).sum()))
    appendix=torch.cat((prior_rows[:,:4],matched_tier,grant[:,None],cost[:,None],
                        validated[:,None],charged[:,None],colony[:,None]),1)
    return dict(tier_expected=int(label_event.sum()),tier_confirmed=int(validated.sum()),
                tier_shifted=near,fee_expected=int(label_fee.sum()),fee_sync=int(charged.sum()),
                first_compatible=int((colony&causes[:,4].bool()).sum()),
                total_grants=counts.sum((1,2,4)).tolist(),fee_clock=sync.sum((1,2)).tolist(),
                delayed_clock=delay.sum((1,2)).tolist(),rewards=grants.sum((1,2)).tolist(),
                first=first.sum((1,2)).tolist(),cases=appendix.tolist())
