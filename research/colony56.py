"""Condition on surviving first-colony option markers. Do not infer choices from money."""
from hashlib import sha256
import json
import torch
from .match56 import amounts
from .grants56 import counters,choices
from .joint54 import S,KEYS,bound,metrics

MARKERS='9cd76c31abc760faaf6f20a122867d89839531c25e9cb7591db291ff51cdc675'
# Regular organic subjects in the checked panel. Research versus stock rewards
# are distinct and research grants are not placed into material accounts.
STOCK=(-1,7,-1,3,-1,0,1,2)


def assign(info,first,prior):
    active=torch.zeros_like(first)
    counts=torch.zeros_like(prior[...,:8])
    stat=dict(marker=0,hive=0,already_settled=0,unknown=0)
    for a,t,j,worlds,tag,days,hive,organic,owned in info:
        if not (0<=a<first.size(0) and 0<=t<first.size(1) and 0<=j<first.size(2)):
            raise ValueError('out of range')
        if bool(active[a,t,j]) or not bool(first[a,t,j]):
            raise ValueError('duplicated or unrelated colony')
        active[a,t,j]=True
        if worlds!=1 or not organic or owned<2:
            raise ValueError('different colony or species type')
        if not -1<=tag<len(STOCK) or (tag<0 and days):
            raise ValueError('invalid option')
        # The same flag is also set by progress.7 on the third or later
        # world. That branch has no reward, including for organic hives.
        if owned>2:
            if tag>=0:
                raise ValueError('option on a later colony')
            stat['already_settled']+=1
            continue
        if tag>=0:
            if not 7170<=days<=7200 or hive:
                raise ValueError('invalid marker age or government')
            stat['marker']+=1
            key=STOCK[tag]
        elif hive:
            # Unique normal organic hive option. Treat separately from markers.
            stat['hive']+=1
            key=2
        else:
            stat['unknown']+=1
            continue
        if key>=0:
            counts[a,t,j,key]=1
    if not torch.equal(active,first):
        raise ValueError('incomplete marker census')
    goods=amounts(prior[...,:8])[...,0]*counts
    return goods,stat


def confirmed(path,device):
    blob=(path/'colonies.json').read_bytes()
    if sha256(blob).hexdigest()!=MARKERS:
        raise ValueError('wrong colony sample')
    outcomes=json.loads(blob)
    first,prior=choices(counters(path,device))[3:5]
    return assign(outcomes['cases'],first,prior)


def revised(path,device='cuda'):
    from .bridge56 import conditioned
    grants,census=confirmed(path,device)
    projected,truth,valid=conditioned(path,device)
    before=truth-bound(projected,KEYS)
    after=truth-bound(projected+grants[:3],KEYS)
    start=metrics(before,valid)
    active=(grants[:3]!=0)&valid
    activity=grants.any(-1)
    return dict(census=census,prior=start,revised=metrics(after,valid),source=MARKERS,
                awards=grants[activity].tolist(),indices=activity.nonzero().tolist(),
                worsened=int(((after.abs()>before.abs())&valid).sum()),
                between=metrics(after,active),cases=active.sum((0,1,2)).tolist(),
                over=((after.abs()>S)&valid).sum((0,1,2)).tolist(),
                control=[int(((before[:,1:]==grants[:3,:-1])&active[:,:-1]).sum()),
                         int(((before[:,:-1]==grants[:3,1:])&active[:,1:]).sum())])


def external(path,device='cuda',additional=None):
    """Reconcile both independent histories in full. No lookup of exceptional rows."""
    from .secondary56 import structure
    from .control56 import crosscheck
    from .grants56 import scoped
    original=crosscheck(path,device)
    raw,truth,start,limit,x=structure(path,device)[:5]
    block=slice(3,5)
    grants=confirmed(path,device)[0][block,...,:2]
    source=counters(path,device)
    counts,tiers,fee,first,prior=choices(source)[:5]
    if not torch.equal(first[block],x[...,18].bool()):
        raise ValueError('mixed first-colony flags')
    # tiers.xz zeroes income on every non-trigger month (lab.counters56.sparse).
    timer=source[block,...,20]
    kept=first[block]|counts[block].any(-1).any(-1)|((timer[:,1:]>0)&(timer[:,:-1]==0))
    if not torch.equal(prior[block,...,:2],x[...,33:35]*kept[...,None]):
        raise ValueError('mixed prior revenues')
    credit=tiers[block]+grants
    gross=raw.clone()
    gross[...,0]-=fee[block]
    if additional is not None:
        if additional.shape!=gross.shape or additional.dtype!=gross.dtype:
            raise ValueError('unmatched event shape')
        gross=gross+additional
    # Two temporal hypotheses. A reward booked before sales is clipped
    # by the opening limit. Keep both orders visible.
    early=torch.where(x[...,12:14]<0,scoped(credit,start,limit),credit)
    valid=(start>=0)&(truth>=0)
    late_error=truth-(gross+credit).clamp_min(0)
    error=truth-(gross+early).clamp_min(0)
    overlap=(credit!=early)&valid
    unresolved=(error.abs()>S)&valid
    info=[]
    for a,t,j,k,*_ in original['unmatched_rows']:
        key=(a,t,j,k)
        info.append([*key,int(tiers[block][key]),int(grants[key]),int(early[key]),int(error[key])])
    return dict(late=metrics(late_error,valid),early=metrics(error,valid),
                different=int(overlap.sum()),cases=info,
                unresolved=torch.cat((unresolved.nonzero(),error[unresolved][:,None]),1).tolist())
