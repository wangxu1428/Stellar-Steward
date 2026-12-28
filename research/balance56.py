"""Join replay ledgers and test a common fee change across an empire's entire market."""
from hashlib import sha256
from itertools import combinations
import json
import torch
from .calendar56 import reconstruct,stagger,curve,value
from .depth56 import data,project,fees
from .bridge56 import summary
from .joint54 import S,KEYS,bound,metrics

CLOCK='5925275cbd4b5d3b8a182b0052ad1ae6e962729f918984f00a2bab7281c3ca64'


def tariffs(level,last,units,count,early,late):
    """Each row is one endpoint-compatible schedule, columns are switch days.

    Deliberately accepts no observed cash. The smaller block counts have more
    candidate sizes than the restricted higher-order search.
    """
    from .fills56 import templates
    volume=abs(units)
    if count==1:
        parts=[(volume,)]
    elif count==2:
        parts=[(i,volume-i) for i in range(1,volume)]
    elif count in (3,4):
        parts=templates([volume],count)
    else:
        raise ValueError('unsupported number of fills')
    if not parts:
        raise ValueError('no fill template')
    phase=level.new_tensor(list(combinations(range(30),count)))
    blocks=level.new_tensor(parts)*(1 if units>0 else -1)
    rows=[]
    for days in phase.split(max(1,100000//len(parts))):
        current=level
        products=[]
        for i in range(count):
            elapsed=days[:,i] if i==0 else days[:,i]-days[:,i-1]
            size=blocks[:,i,None]
            gross,current=curve(stagger(current,elapsed),size)
            products.append((value(gross,size,early),value(gross,size,late)))
        rule=stagger(current,30-days[:,-1])==last
        pattern,index=rule.nonzero().T
        switch=torch.arange(31,device=level.device)
        prices=sum(torch.where(days[index,i,None]<switch,a[pattern,index,None],
                               b[pattern,index,None]) for i,(a,b) in enumerate(products))
        rows.append(prices)
    return torch.cat(rows)


def shared(p,level,quotes):
    # Join all instruments using the same effective day, before any comparison
    # with a treasury. Retain all possibilities, including duplicate schedules.
    table=fees(quotes)
    output={}
    for ref in p.switched.nonzero().tolist():
        a,t,j=ref
        active=(p.legs[:,:3]==p.legs.new_tensor(ref)).all(1)
        legs=active.nonzero().flatten().tolist()
        combos=level.new_zeros((1,31))
        for leg in legs:
            k=int(p.legs[leg,3])
            rows=tariffs(level[a,t,j,k],level[a,t+1,j,k],int(p.lots[leg]),
                         int(p.size[leg]),table[a,t,j,k],table[a,t+1,j,k])
            if len(rows)!=int(p.count[leg]) or not len(rows):
                raise ValueError('inconsistent schedule count')
            if len(rows)*len(combos)>50000:
                raise ValueError('too many joint hypotheses')
            combos=(combos[:,None,:]+rows[None,:,:]).reshape(-1,31)
        output[tuple(ref)]=combos
    return output


def project_ledger(path,device):
    from .civic56 import projection
    raw,actual,valid,_,_=projection(path,device)
    vol,levels,q,observed=data(path,device)
    reference=project(vol,q[:,:-1],levels[:,:-1])[0]['middle']
    p=reconstruct(vol,levels,q,4)
    if (p.size==0).any():
        raise ValueError('unresolved execution')
    outcomes=shared(p,levels,q)
    projected=raw.clone()
    projected[...,6]+=(p.forecast-reference)[:3]
    return projected,actual,valid,raw,p,observed,outcomes


def planning_clock(path,forecast,outcomes):
    # Test the prior month's resource-target refresh day as a proxy for AI
    # decisions. A matching later refresh is corroboration, not the decision log.
    raw=(path/'feeclock.json').read_bytes()
    if sha256(raw).hexdigest()!=CLOCK:
        raise ValueError('changed resource planning timestamps')
    dates=json.loads(raw)
    if [tuple(row[:3]) for row in dates]!=sorted(outcomes):
        raise ValueError('missing tariff evidence')
    proposal=forecast.clone()
    intervals=[]
    for a,t,j,day,current,learned in dates:
        if not learned or not 1<=day<=30:
            raise ValueError('unsupported tariff change')
        costs=outcomes[a,t,j][:,day-1]
        proposal[a,t,j]=(costs.amin()+costs.amax())//2
        intervals.append(dict(key=[a,t,j],day=day,refresh=current,
                              low=int(costs.amin()),high=int(costs.amax())))
    return proposal,intervals


def from_clock(path,device):
    revised,actual,valid,_,p,_,outcomes=project_ledger(path,device)
    proposal,_=planning_clock(path,p.forecast,outcomes)
    revised[...,6]+=(proposal-p.forecast)[:3]
    return revised,actual,valid


def audit(path,device='cuda'):
    revised,actual,valid,prior,p,observed,outcomes=project_ledger(path,device)
    gap=actual-bound(revised,KEYS)
    previous=actual-bound(prior,KEYS)
    large=(gap.abs()>S)&valid
    info=summary(actual,revised,valid)
    proposal,intervals=planning_clock(path,p.forecast,outcomes)
    timed=revised.clone()
    timed[...,6]+=(proposal-p.forecast)[:3]
    info.update(clock=summary(actual,timed,valid),schedule=intervals,
                execution=metrics(observed-proposal,p.account))
    reliable=p.certain
    exact_range=reliable&(p.low==p.high)
    low=(observed<p.low)&reliable
    high=(observed>p.high)&reliable
    offset=torch.where(low,p.low-observed,torch.where(high,observed-p.high,0))
    joint=[]
    for ref,matrix in outcomes.items():
        truth=observed[ref]
        diff=(matrix-truth).abs()
        joint.append(dict(key=ref,distinct=len(matrix.unique()),combinations=len(matrix),
                          observed=int(truth),opening=int(p.forecast[ref]),
                          min_gap=int(diff.min()),compatible=(diff<=S).any(0).nonzero().flatten().tolist(),
                          exact=(diff==0).any(0).nonzero().flatten().tolist(),
                          alternatives=matrix.tolist()))
    foreign=[]
    for shift in (-1,1):
        proposed=torch.roll(p.forecast,shift,1)
        proposed[:,0 if shift>0 else -1]=0
        foreign.append(metrics(observed-proposed,reliable))
    info.update(over=large.sum((0,1,2)).tolist(),new=int((large&(previous.abs()<=S)).sum()),
                worse=int(((gap.abs()>previous.abs())&valid).sum()),
                uncertain=int((reliable&~exact_range).sum()),interval=metrics(offset,reliable),
                fixed=metrics(observed-p.forecast,exact_range),prior_rate=metrics(
                    observed-p.forecast,p.account),stable=metrics(observed-p.forecast,reliable),
                shifted=foreign,transitions=joint,
                remaining=torch.cat((large.nonzero(),gap[large][:,None]),1).tolist())
    return info
