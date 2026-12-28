"""Combined one-step comparisons. All history-conditioned remedies stay outside simulate()."""
import torch
from .joint54 import S,KEYS,bound,metrics,acts
from .cost55 import inputs,components
from .reconcile56 import load_extra,ownership
from .frozen55 import baseline
from .match56 import amounts
from .grants56 import counters,choices
from .depth56 import data,project
from .settle56 import evidence,packs
from .secondary56 import audit as follow
from .industrial56 import start
from .production56 import inputs as opening_inputs


def summary(target,raw,known):
    gap=target-bound(raw,KEYS)
    return dict(total=metrics(gap,known),by={k:metrics(gap[...,j],known[...,j])
                 for j,k in enumerate(KEYS)})


def _policy(path,device):
    a,v,p,z,o,_,recruits,pairs,hook=inputs(path,device)
    ev,scope,paid=load_extra(path,device)
    traces,first=evidence(path,device)
    _,gross,valid,actual=baseline(a,v,p)
    orders,moves,_,tradition,leaders,_=components(ownership(z,scope,paid,True),o,
        torch.zeros_like(pairs),recruits,torch.zeros_like(pairs),hook)
    paid_only=gross-orders-moves-tradition-leaders
    paid_only[...,:2]-=paid[...,3:5]
    pre=paid_only.clone()
    pre[...,1]+=ev[...,2]+scope[...,2]+scope[...,3]
    if not torch.equal(scope[...,3],traces[:3,...,2]) or traces[:3,...,:2].any():
        raise ValueError('unattributed orbital order')
    counts,receipts,fees,firsts,bases,ethics,sync,delay=choices(counters(path,device))
    if not torch.equal(scope[...,4],firsts[:3].long()):
        raise ValueError('first colony identity')
    first_match=(scope[...,4]>0)|(scope[...,6]>0)
    if not torch.equal(scope[...,7:9][first_match],bases[:3,...,:2][first_match]):
        raise ValueError('mismatched prior income')
    # Timers and reward counters are selected without reading an ending stock.
    logged=pre.clone()
    logged[...,:2]+=receipts[:3]
    logged[...,0]-=fees[:3]
    if torch.any(traces[:3,...,5]!=traces[:3,...,6]):
        raise ValueError('decision crosses a population tier')
    timed=logged.clone()
    timed[...,3]-=traces[:3,...,5]
    volume,levels,quotes,change=data(path,device)
    table,_=project(volume,quotes[:,:-1],levels[:,:-1])
    legacy,known=acts(v,p)
    if not known.all() or not torch.equal(table['legacy'][:3],legacy[...,6]):
        raise ValueError('unpriced original market transaction')
    current=timed.clone()
    current[...,6]+=table['middle'][:3]-legacy[...,6]
    return (paid_only,pre,logged,timed,current,actual,valid,paid,counts,sync,traces,ethics,
            firsts,bases)


def conditioned(path,device):
    return _policy(path,device)[4:7]


def review(path,device='cuda',include_rows=False):
    (paid_only,pre,logged,timed,current,actual,valid,paid,counts,sync,traces,ethics,
     firsts,bases)=_policy(path,device)
    result={k:summary(actual,x,valid) for k,x in [('paid',paid_only),('refund_scenario',pre),
             ('branch_counters',logged),('timed',timed),('execution',current)]}
    gap=actual-bound(current,KEYS)
    raw=actual-current
    over=(gap.abs()>S)&valid
    allowed=ethics[:3]
    # Compatibility diagnostics only. Do not apply the best-matching reward to the ledger.
    branches=torch.zeros_like(raw,dtype=torch.bool)
    branches[...,0]=allowed[...,0].bool()
    branches[...,1]=allowed[...,1].bool()
    branches[...,2]=(allowed[...,4]+allowed[...,5])>0
    branches[...,3]=allowed[...,2].bool()
    branches[...,7]=allowed[...,3].bool()
    offers=amounts(bases[:3,...,:8])[...,0]
    compatible=(offers==raw)&branches&firsts[:3,...,None]&over
    col=compatible.sum((0,1,2)).tolist()
    result['offers']=col
    result['first_ambiguity']=int((compatible.sum(-1)>1).sum())
    result['relative']=dict(
        improved=int((valid&(gap.abs()<(actual-bound(pre,KEYS)).abs())).sum()),
        worsened=int((valid&(gap.abs()>(actual-bound(pre,KEYS)).abs())).sum()),
        new_large=int((over&((actual-bound(pre,KEYS)).abs()<=S)).sum()))
    result['residuals']=over.sum((0,1,2)).tolist()
    result['main_receipts']=dict(payments=int((paid[...,3:5]>0).sum()),
         rewards=int(counts[:3,...,:2,:].sum()),synchronous=int(sync[:3].sum()),
         decisions=int(traces[:3,...,7].sum()))
    if include_rows:
        result['rows']=torch.cat((over.nonzero(),gap[over][:,None],raw[over][:,None],
                                   compatible.long()[over][:,None]),1).tolist()
    return result


def controls(root,device='cuda'):
    # Check the exceptional cases using a new field (tier counters). Which
    # outcome was selected is never inferred from which amount came closest.
    _,paid,fee,first,_,_,_,_=choices(counters(root,device))
    entries=follow(root,device)['residuals']
    _,obs,old,vol,_,_=packs(root,device)
    limit=opening_inputs(start(root,'main')['empires'],device).limit
    result=[]
    for row in entries:
        a,t,j,k,_,raw=row['case']
        g=a+3
        reward=int(paid[g,t,j,k])
        space=int(limit[j,k]-old[g,t,j,k])
        sale=int(vol[g,t,j,k+5])
        eligible=bool(first[g,t,j])
        mismatch=raw-reward
        result.append(dict(case=row['case'][:4],independent_tier=reward,free_space=space,
                    first=eligible,sold=sale,remaining_after_counter=mismatch,
                    raw_after_structure=row['after'],
                    paired_delta=[int(v) for v in (obs[g,t,j,:8]-old[g,t,j]-obs[g,t,j,8:16])]))
    return result
