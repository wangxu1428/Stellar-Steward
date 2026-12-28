"""Fixed-point internal-market calendar and retrospective execution evidence."""
from types import SimpleNamespace
import torch
from .quotes56 import S,ALL_LOTS,fees,walk


def curve(level,lots):
    return walk(level,lots,fractional=True)


def day(level):
    # Invert C/(t-t0)+D, advance 1/3 of a normalized day and map back.
    # With the same t0 in both transforms the offset cancels. Each division
    # truncates separately. Test epsilon before, not after, advancing.
    distance=torch.where(level>0,level+1333*S//10,20*S-level)
    c=torch.where(level>0,320000,45000)*S*S
    future=c//(c//distance+S//3)
    return torch.where(level.abs()<3*S//10,0,level-level.sign()*(distance-future))


def advance(x,n):
    if type(n) is not int or not 0<=n<=30:
        raise ValueError('unsupported timing')
    for _ in range(n):
        x=day(x)
    return x


def stagger(x,n):
    for i in range(30):
        x=torch.where(n>i,day(x),x)
    return x


def value(gross,lots,fee):
    # Proceeds are truncated separately for each sale.
    charged=gross*(100+lots.sign()*fee)//100
    return torch.where(lots<0,charged//S*S,-charged)


def prices(gross,lots,a,b):
    return torch.stack((value(gross,lots,a),value(gross,lots,b)),-1)


def single(first,last,lots,early,late):
    phases=torch.arange(30,device=first.device)
    levels=stagger(first[:,None],phases)
    gross,after=curve(levels,lots[:,None])
    diff=(stagger(after,30-phases)-last[:,None]).abs()
    closest=diff.amin(1)
    kept=(diff==closest[:,None])
    cash=prices(gross,lots[:,None],early[:,None],late[:,None])
    lo=cash.masked_fill(~kept[...,None],10**15).amin((1,2))
    hi=cash.masked_fill(~kept[...,None],-10**15).amax((1,2))
    index=diff.argmin(1)
    base=cash[:,:,0].gather(1,index[:,None])[:,0]
    return SimpleNamespace(levels=levels,error=closest,n=kept.sum(1),
                           mid=base,lo=lo,hi=hi,phase=index)


def paired(trial,last,lots,early,late):
    # Enumerate two ordered fills only for legs the single-fill hypothesis
    # could not reproduce. The opening and closing depths fix feasibility;
    # the change in trade stock is never passed to this search.
    missed=(trial.error!=0)&(lots.abs()>1)
    lengths=(lots.abs()-1)*missed
    ref=torch.repeat_interleave(torch.arange(len(last),device=last.device),lengths)
    offsets=(lengths.cumsum(0)-lengths)[ref]
    parts=torch.arange(len(ref),device=last.device)-offsets+1
    first=lots[ref].sign()*parts
    second=lots[ref]-first
    cases=torch.zeros_like(last)
    minimum=torch.full_like(last,10**15)
    maximum=-minimum
    split_low=minimum.clone()
    split_high=maximum.clone()
    phases=torch.triu_indices(30,30,offset=1,device=last.device)
    if not len(ref):
        return torch.zeros_like(last,dtype=torch.bool)
    for a,b in phases.split(96,dim=1):
        x=trial.levels[ref[:,None],a]
        g1,after=curve(x,first[:,None])
        g2,after=curve(stagger(after,b-a),second[:,None])
        hit=stagger(after,30-b)==last[ref,None]
        cases.index_add_(0,ref,hit.sum(1))
        rate0=early[ref,None]
        rate1=late[ref,None]
        v=value(g1,first[:,None],rate0)
        w=value(g2,second[:,None],rate0)
        # Either fill sees opening fees, both see closing fees, or a change
        # separates the fills. A switch back is not posited.
        first_late=value(g1,first[:,None],rate1)
        last_late=value(g2,second[:,None],rate1)
        cash=torch.stack((v+w,v+last_late,first_late+last_late),-1)
        floor=cash.amin(-1).masked_fill(~hit,10**15).amin(1)
        ceil=cash.amax(-1).masked_fill(~hit,-10**15).amax(1)
        minimum.scatter_reduce_(0,ref,floor,'amin')
        maximum.scatter_reduce_(0,ref,ceil,'amax')
        split_low.scatter_reduce_(0,ref,(v+w).masked_fill(~hit,10**15).amin(1),'amin')
        split_high.scatter_reduce_(0,ref,(v+w).masked_fill(~hit,-10**15).amax(1),'amax')
    pair=cases>0
    trial.lo=torch.where(pair,minimum,trial.lo)
    trial.hi=torch.where(pair,maximum,trial.hi)
    # Midpoint is explicitly a diagnostic estimator, not a unique invoice.
    trial.mid=torch.where(pair,(split_low+split_high)//2,trial.mid)
    trial.n=torch.where(pair,cases,torch.where(missed,0,trial.n))
    return pair


def reconstruct(volume,levels,quotes,limit=2):
    if limit not in (2,3,4):
        raise ValueError('unsupported execution limit')
    if (volume.ndim!=4 or volume.shape[-1]!=2*len(ALL_LOTS) or
            quotes.shape!=(*volume.shape[:1],volume.size(1)+1,*volume.shape[2:]) or
            levels.shape!=(*quotes.shape[:3],len(ALL_LOTS))):
        raise ValueError('bad market dimensions')
    buy,sell=volume.chunk(2,-1)
    if ((buy>0)&(sell>0)).any() or (volume<0).any():
        raise ValueError('mixed directions need a separate history')
    unit=volume.new_tensor(ALL_LOTS)*S
    if ((buy-sell)%unit).any():
        raise ValueError('unknown partial lot')
    active=(buy+sell)>0
    idx=active.nonzero()
    lots=((buy-sell)//unit)[active]
    if (lots.abs()>200).any():
        raise ValueError('unsupported cumulative volume')
    pct=fees(quotes)
    first=levels[:,:-1][active]
    last=levels[:,1:][active]
    opening=pct[:,:-1][active]
    closing=pct[:,1:][active]
    changed=opening!=closing
    estimate=single(first,last,lots,opening,closing)
    one=estimate.error==0
    approx=estimate.mid.clone()
    two=paired(estimate,last,lots,opening,closing)
    identified=one|two
    sizes=one.long()+two*2
    if limit>=3:
        from .fills56 import longer
        for count in range(3,limit+1):
            done=longer(estimate,last,lots,opening,closing,~identified,count)
            identified|=done
            sizes+=done*count

    def scatter(x):
        buf=torch.zeros_like(buy)
        buf[active]=x.long()
        return buf.sum(-1)
    account=active.any(-1)
    switch=scatter(changed)>0
    certain=(scatter(~identified)==0)&account&~switch
    return SimpleNamespace(active=active,account=account,certain=certain,switched=switch,
        low=scatter(estimate.lo),high=scatter(estimate.hi),single=scatter(approx),
        forecast=scatter(estimate.mid),legs=idx,one=one,two=two,changed=changed,
        lots=lots,error=estimate.error,count=estimate.n,size=sizes)


def audit(path,device='cuda',limit=2):
    from .depth56 import data,project
    from .joint54 import metrics
    vol,level,quotes,actual=data(path,device)
    p=reconstruct(vol,level,quotes,limit)
    naive=project(vol,quotes[:,:-1],level[:,:-1])[0]['middle']
    inactive=(~p.active)&(level[:,:-1]!=0)
    decay_error=advance(level[:,:-1],30)-level[:,1:]
    result={'passive':metrics(decay_error,inactive),'schedules':dict(
        legs=len(p.one),single=int(p.one.sum()),paired=int(p.two.sum()),
        multiple=int(((p.count>1)&(p.size>0)).sum()),sizes=p.size.bincount(minlength=limit+1).tolist(),
        unsolved=int((p.size==0).sum()),fee_changes=int(p.changed.sum()))}
    for k,part in [('main',slice(None,3)),('extra',slice(3,5)),('sixth',slice(5,6))]:
        def measures(x,mask):
            return metrics((actual-x)[part],mask[part])
        result[k]=dict(original=measures(naive,p.account),one_fill=measures(p.single,p.account),
                       opening_fees=measures(p.forecast,p.account),
                       resolved=measures(p.forecast,p.certain),
                       partial=measures(naive,p.account&~p.certain))
    gap=actual-p.forecast
    result['switched']=torch.cat((p.switched.nonzero(),torch.stack(
        [a[p.switched] for a in [p.low,actual,p.high,p.forecast]],1)),1).tolist()
    result['remaining']=torch.cat((p.legs,p.lots[:,None],p.error[:,None],
                    gap[tuple(p.legs[:,:3].T)][:,None]),1)[p.size==0].tolist()
    result['above']=torch.cat(((gap.abs()>S).nonzero(),gap[gap.abs()>S][:,None]),1).tolist()
    return result
