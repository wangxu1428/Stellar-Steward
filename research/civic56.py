"""Apply independent activation evidence before clamping the cash ledger."""
from hashlib import sha256
import json
import torch
from .joint54 import S,KEYS,bound,metrics
from .bridge56 import summary
from .score56 import unpack
from .returns56 import register,revised
from .doctrine56 import rates,OFFICIALS
from .industrial56 import start

SAMPLE='c2023e2fc810568760ae0cb62a1103d148e9712e529031937a547193b231641e'
STANCE='61c26ba7bfd5891be6e6197a3ec08725158b531a0f7584500303ace1c165f748'


def context(path,device):
    x=torch.tensor(unpack(path,'civic',(5,240,11,20),SAMPLE),device=device)
    receipts=register(path,device)
    if not torch.equal(x[...,3:5],receipts[:5,...,:2]):
        raise ValueError('outpost prices changed')
    raw=(path/'stances.json').read_bytes()
    if sha256(raw).hexdigest()!=STANCE:
        raise ValueError('incorrect operation scope')
    rows=torch.tensor(json.loads(raw),device=device)
    if not torch.equal((x[...,11]>0).nonzero(),rows[:,:3]):
        raise ValueError('missing diplomatic regime')
    cooperative=torch.zeros_like(x[...,11])
    a,t,j,flag=rows.T
    cooperative[a,t,j]=flag
    return x,cooperative


def charges(x,cooperative):
    if (x[...,19].any() or x[...,15].any() or x[...,9].any() or
            (x[...,11]!=x[...,12]).any()):
        raise ValueError('unsupported modifier or operation')
    # Only newly taken edicts. Operating costs are already in the budget.
    activation=x[...,6]*x[...,7]*(S//100)
    # Observed gather-information starts only. The fee has two independent
    # effects: the active foreign policy and the officials in office.
    cost=20*S*(100+25*cooperative-x[...,13])//100
    if (cost<0).any():
        raise ValueError('unsupported operation price')
    return activation,x[...,12]*cost


def route_prices(path,x,device):
    institutions=torch.tensor(unpack(path,'officials',(3,241,11,16),OFFICIALS),device=device)
    bonus=torch.tensor([x['bonus'] for x in start(path,'main')['empires']],device=device)
    mask=x[...,0]>0
    out={}
    for label,base in [('prior',institutions[:,:-1]),('after',institutions[:,1:])]:
        p=rates(base,bonus)
        leader=10*base[...,8]+15*base[...,9]+20*base[...,10]
        mult=(200-40*base[...,0]-100*base[...,1]-20*base[...,3]-40*base[...,4]-leader).clamp_min(20)
        alloy=p.outpost*x[...,0]
        terms={'flat':p.adjacent*x[...,0],'opening_map':75*mult*x[...,1]//200*S,
               'closing_map':75*mult*x[...,2]//200*S,
               'closing_split':(x[...,0]*p.adjacent+(x[...,2]-x[...,0])*
                                ((150*mult//200)*S-p.adjacent))}
        out[label]=dict(orders=int(x[...,0].sum()),charges=int(mask.sum()),
                        metals=metrics(alloy-x[...,3],mask),
                        influence={name:metrics(v-x[...,4],mask) for name,v in terms.items()})
    return out


def projection(path,device):
    x,stance=context(path,device)
    edicts,spy=charges(x,stance)
    raw,actual,valid=revised(path,device)
    post=raw.clone()
    post[...,7]-=edicts[:3]
    post[...,5]-=spy[:3]
    return post,actual,valid,raw,x


def audit(path,device='cuda'):
    post,actual,valid,prior,x=projection(path,device)
    original=actual-bound(prior,KEYS)
    gap=actual-bound(post,KEYS)
    changed=(post!=prior)&valid
    bad=(gap.abs()>S)&valid
    delta=prior-post
    negative=[]
    for i in (-1,1):
        other=torch.roll(delta,i,1)
        other[:,0 if i>0 else -1]=0
        negative.append(int(((other!=0)&(original==-other)&valid).sum()))
    summary0=summary(actual,post,valid)
    fields={}
    for index in (5,7):
        active=changed[...,index]
        fields[KEYS[index]]=dict(before=metrics(original[...,index],active),
                                 after=metrics(gap[...,index],active))
    return dict(total=summary0['total'],over=bad.sum((0,1,2)).tolist(),by=summary0['by'],
                changes=fields,shifted=negative,counts=x[...,5:7].sum((1,2)).tolist(),
                prices=route_prices(path,x[:3],device),
                worse=int(((gap.abs()>original.abs())&valid).sum()),
                new_large=int((bad&(original.abs()<=S)).sum()),
                remaining=torch.cat((bad.nonzero(),gap[bad][:,None],original[bad][:,None],
                                     delta[bad][:,None]),1).tolist())
