"""Opening-only projections; realized exits, bills, counters and flow are labels."""
import torch
from .joint54 import KEYS, ARMS, metrics, bound, S


def forecast(window,horizon=1):
    # [arm, origin, country, field, 4 months ending at opening]
    if window.shape[-2:]!=(27,4) or horizon<1:
        raise ValueError('four opening snapshots required')
    now=window[..., -1]
    changes=torch.diff(window[...,8:16,:],dim=-1)
    trend=torch.cat((changes,torch.zeros_like(changes[...,:2])),dim=-1).median(-1).values
    people=window[...,16:24,:]
    known=(people>=0).all(dim=(-1,-2))
    delta=torch.diff(people,dim=-1)
    growth=delta.median(-1).values
    # Match the most recent change against the median of three observed changes.
    shock=(delta[...,-1]!=growth).any(-1)
    queue=(now[...,25]>0)|(now[...,26]>0)|(now[...,24]!=window[...,24,-2])
    guard=shock|queue|~known
    slope=torch.where(guard[...,None],0,trend)
    net=now[...,8:16]
    stock=now[...,:8]
    base=stock+horizon*net
    return dict(flat=bound(base,KEYS),trend=bound(base+horizon*trend,KEYS),
                joint_risk=queue&shock&known,
                linked=bound(base+horizon*slope,KEYS),net=net+slope,
                population_jobs=(now[...,16:24]+growth*horizon).clamp_min(0),
                known=known,shock=shock,queue=queue,guard=guard,
                exits=now[...,25],sites=now[...,24]-now[...,25])


def evaluate(a,exits):
    result={}
    for horizon in (1,3,12):
        window=a[:,:-horizon,:,:27].unfold(1,4,1)
        f=forecast(window,horizon)
        start=window[...,-1]
        target=a[:,3+horizon:]
        mask=(target[...,:8]>=0)&(start[...,:8]>=0)
        def compare(sub):
            return {k:metrics(f[k]-target[...,:8],mask&sub[...,None])
                    for k in ('flat','trend','linked')}
        result[horizon]=dict(all=compare(torch.ones_like(f['known'])),
                             second_decade=compare((torch.arange(target.shape[1],device=a.device)+3>=120)[None,:,None]))
        if horizon!=1:
            continue
        current=target[...,16:24]
        valid=f['known']&(current>=0).all(-1)
        seen=exits[:,3:,:,0]
        def accuracy(pred,observed,ok):
            diff=(pred-observed).abs()[ok]
            return dict(n=diff.numel(),exact=int((diff==0).sum()),total=int(diff.sum()))
        result['workforce']={}
        for label,idx in [('population',slice(0,1)),('occupations',slice(1,8))]:
            result['workforce'][label]=[accuracy(v[...,idx],current[...,idx],valid)
                                        for v in (start[...,16:24],f['population_jobs'])]
        result['sites']=[accuracy(v,target[...,24],torch.ones_like(valid))
                         for v in (start[...,24],f['sites'])]
        result['exit']=dict(expected=int(f['exits'].sum()),observed=int(seen.sum()),
                            both=int(torch.minimum(f['exits'],seen).sum()),
                            unknown=int((start[...,26]>0).sum()))
        result['flow']=[metrics(v-target[...,8:16],mask) for v in (start[...,8:16],f['net'])]
        result['by_arm']={name:[metrics((f[k]-target[...,:8])[i],mask[i])
                                for k in ('trend','linked')] for i,name in enumerate(ARMS)}
        groups={}
        for name,group in [('lead',f['exits']>0),('other',f['exits']==0),
                           ('joint',f['joint_risk']),('stable',~f['guard'])]:
            m=group&valid
            jobs=(start[...,17:24]!=target[...,17:24]).any(-1)
            large=(((start[...,8:16]-target[...,8:16]).abs()>S)&mask).any(-1)
            groups[name]=dict(n=int(m.sum()),changed=int((m&jobs).sum()),
                              changed_and_flow=int((m&jobs&large).sum()),
                              linked=compare(m)['linked'])
        result['groups']=groups
    return result
