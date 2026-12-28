"""Audit frozen stock exceptions. Never expose audit-only signals to a forecast."""
from collections import Counter
import torch

S=100000
BASE={'energy':1,'food':1,'minerals':1,'consumer_goods':2,'alloys':4}
TRACE=('energy','unity','alloys','influence')


def bound(stock,keys):
    y=stock.clamp_min(0)
    y[...,keys.index('influence')].clamp_max_(1000*S)
    return y


def direction(start,end,base):
    # Twice the midpoint. Ordinary relaxation towards the base is inconclusive.
    if not start or not end or min(*start,*end)<0:
        return 0
    p,q,b=sum(start),sum(end),2*base*S
    return int(q>max(b,p)+2)-int(q<min(b,p)-2)


def evidence(p,keys,key,gap):
    before,after=p['prices']
    moves={k:direction(before.get(k),after.get(k),b) for k,b in BASE.items()}
    opening=lambda k:p['values'][keys.index(k)][4]
    snapshots=[]
    paired=0
    for date,kind,*v in p['events']:
        if key in TRACE:
            snapshots.append((date,kind,v[TRACE.index(key)]-opening(key)))
        if kind=='move' and key=='energy':
            unity=v[1]-opening('unity')
            if unity<0 and v[0]-opening(key)==gap and gap<=10*unity:
                paired=10*unity
    rem=gap-paired
    if key=='influence' and opening(key)+p['values'][keys.index(key)][6]>1000*S and p['values'][keys.index(key)][5]==1000*S:
        why='cap'
    elif paired and not rem:
        why='move_pair'
    elif moves.get(key,0)*rem>0:
        why='move_and_quote' if paired else 'quote'
    elif key=='trade' and any(moves.values()):
        why='trade_with_quote'
    elif snapshots and any(x[2]==gap for x in snapshots):
        why='already_visible'
    elif snapshots and any(x[2] for x in snapshots):
        why='partial_or_mixed'
    else:
        why='no_receipt'
    return dict(group=why,paired_energy=paired/S,remainder=rem/S,
                quote_directions=' '.join(k+('+' if d>0 else '-') for k,d in moves.items() if d),
                trace=' '.join(f'{d}/{k}/{v/S}' for d,k,v in snapshots))


def audit(data,device='cuda'):
    keys=data['keys']
    panels=data['panels']
    a=torch.tensor([p['values'] for p in panels],dtype=torch.int64,device=device)
    old=a[...,4]+a[...,6]
    delta=torch.diff(a[...,:4],dim=-1)
    step=a[...,3]+torch.cat((delta,torch.zeros_like(delta[...,:2])),dim=-1).median(dim=-1).values
    err=a[...,5]-(a[...,4]+step).clamp_min(0)
    post=a[...,5]-old.clamp_min(0)
    ids=((err.abs()>S)&(post.abs()>S)).nonzero().tolist()
    expected=sorted([i,panels[i]['year'],keys[j],int(post[i,j]),int(err[i,j])] for i,j in ids)
    if expected!=sorted(data['cases']):
        raise ValueError('frozen exception set changed')
    out=[]
    for i,year,k,value,error in data['cases']:
        p=panels[i]
        *_,start,end,net=p['values'][keys.index(k)]
        if end-max(0,start+net)!=value:
            raise ArithmeticError('scalar residual')
        gap=end-start-net
        out.append(dict(panel=i,seat=p['seat'],year=year,resource=k,opening=start/S,closing=end/S,
                        net=net/S,old_error=value/S,raw_gap=gap/S,
                        **evidence(p,keys,k,gap)))
    def score(x):
        return dict(over_one=int((x.abs()>S).sum()),abs_sum=int(x.abs().sum())/S)
    return dict(cases=out,groups=dict(Counter(r['group'] for r in out)),n=a.shape[0]*a.shape[1],
                before=score(post),after=score(a[...,5]-bound(old,keys)),
                forecast_before=score(err),forecast_after=score(a[...,5]-bound(a[...,4]+step,keys)))
