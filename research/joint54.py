"""Retrospective settlement and prospective joint diagnostics on archived lab histories."""
import hashlib
import json
import lzma
from pathlib import Path
import numpy as np
import torch
from .ledger54 import bound, BASE, S

KEYS=('energy','minerals','food','consumer_goods','alloys','influence','trade','unity')
ARMS=('native','rule18','gpu18')


def load(path):
    def unpack(name,shape):
        return np.frombuffer(lzma.decompress((path/(name+'.xz')).read_bytes()),dtype='<i8').reshape(shape)
    entries=json.loads((path/'manifest.json').read_bytes())
    if len(set(e['seed'] for e in entries))!=1 or tuple(e['controller'] for e in entries)!=ARMS:
        raise ValueError('arm identity')
    panels=[]
    for i,e in enumerate(entries):
        raw=unpack('panel'+str(i),(36,11,241)).transpose(2,1,0).copy()
        x=np.cumsum(raw,axis=0,dtype=np.int64)
        if hashlib.sha256(x.tobytes()).hexdigest()!=e['sha']:
            raise ValueError('panel digest')
        panels.append(x)
    a=np.stack(panels)
    vol,price=[unpack(k,(10,3,11,241)).transpose(1,3,2,0).copy() for k in ('volume','price')]
    exits=unpack('exits',(3,240,11,3)).copy()
    if np.any(np.diff(vol,axis=1)<0) or np.any(vol<0):
        raise ValueError('counter reset')
    if not np.array_equal(np.diff(a[...,24],axis=1),exits[...,2]-exits[...,1]):
        raise ValueError('queue conservation')
    if np.any(a[:,0,:,:16]!=a[:1,0,:,:16]):
        raise ValueError('unmatched opening')
    return a,vol,price,exits


def metrics(error,valid):
    e=error[valid].abs()
    n=e.numel()
    return dict(n=n,exact=int((e==0).sum()),over=int((e>S).sum()),
                mae=round(int(e.sum())/max(1,n)/S,6),max=int(e.max())/S if n else None)


def acts(vol,price):
    bought,sold=torch.diff(vol,dim=1).chunk(2,dim=-1)
    buy,sell=price[:,:-1].chunk(2,dim=-1)
    # Indicative opening quotes. Never infer a filled price from a future stock.
    known=(((buy>=0)|(bought==0))&((sell>=0)|(sold==0))).all(-1)
    value=((sold*sell-bought*buy).sum(-1)).div(S,rounding_mode='trunc')
    out=vol.new_zeros((*bought.shape[:-1],8))
    out[...,:5]=bought-sold
    out[...,6]=torch.where(known,value,0)
    return out,known


def quote_check(vol,price):
    b,s=torch.diff(vol,dim=1).chunk(2,dim=-1)
    mid=sum(price.chunk(2,dim=-1))
    buy,sell=price.chunk(2,dim=-1)
    known=(buy>=0)&(sell>=0)
    mask=known[:,:-1]&known[:,1:]
    p,q=mid[:,:-1],mid[:,1:]
    ref=price.new_tensor([BASE[k] for k in KEYS[:5]])*2*S
    observed=(q>torch.maximum(p,ref)+2).long()-(q<torch.minimum(p,ref)-2).long()
    hits=(observed!=0)&mask
    flow=(b-s).sign()
    return dict(quoted=int(mask.sum()),flagged=int(hits.sum()),right=int((hits&(observed==flow)).sum()),
                net_trades=int(((flow!=0)&mask).sum()),gross=int(((b+s)>0).sum()),
                false=int((hits&(flow==0)).sum()),wrong=int((hits&(flow*observed<0)).sum()))


def carry(initial,deltas):
    # One time axis, all arms, variants, empires and resources in parallel.
    y=initial
    results={}
    for step,v in enumerate(deltas.unbind(2),1):
        y=bound(y+v,KEYS)
        if step in (1,12,60,120,240):
            results[step]=y
    return results


def replay(a,vol,price):
    stock=a[...,:8]
    valid=(stock[:,:-1]>=0)&(stock[:,1:]>=0)
    if (valid!=valid[:,:1]).any():
        raise ValueError('intermittent missing stock requires restart')
    target=stock[:,1:]
    net=a[:,1:,:,8:16]
    bill=a[:,1:,:,28:36]
    market,known=acts(vol,price)
    physical=market.clone()
    physical[...,6]=0
    steps=torch.stack((net,net-bill,net+market,net-bill+physical,net-bill+market))
    predictions=bound(stock[:,:-1]+steps,KEYS)
    errors=target-predictions
    names=['flow','queue','market','both_no_trade_value','both']
    result=dict(missing_quote=int((~known).sum()),quotes=quote_check(vol,price),
                unpriced=int(a[...,27].sum()),cases=int(valid.sum()))
    result['monthly']={k:metrics(e,valid) for k,e in zip(names,errors)}
    result['uncapped']=metrics(target-(stock[:,:-1]+net).clamp_min(0),valid)
    result['arms']={k:[metrics(e[j],valid[j]) for e in (errors[0],errors[-1])]
                    for j,k in enumerate(ARMS)}
    result['by_resource']={}
    for j,k in enumerate(KEYS):
        m=valid[...,j]
        x,y=errors[0,...,j],errors[-1,...,j]
        result['by_resource'][k]=dict(before=metrics(x,m),after=metrics(y,m),
            improved=int(((x.abs()>y.abs())&m).sum()),worse=int(((x.abs()<y.abs())&m).sum()))
    checkpoints=carry(stock[:,0],steps)
    result['continuous']={i:{k:metrics(v-stock[:,i],valid[:,i-1]) for k,v in zip(names,z)}
                          for i,z in checkpoints.items()}
    result['last_by_arm']={k:[metrics(v[j]-stock[j,-1],valid[j,-1]) for v in (checkpoints[240][0],checkpoints[240][-1])]
                          for j,k in enumerate(ARMS)}
    return result
