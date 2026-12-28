"""Counterexamples from real settlement records. These procedures never run in simulate()."""
import json
import torch
from .score56 import unpack
from .bridge56 import summary,conditioned
from .colony56 import confirmed,external
from .cost55 import inputs
from .settle56 import packs
from .joint54 import S,KEYS,bound,metrics

DIGEST='c9ab70e7fa5517d6bd2ad506628a485726b6074a03f48159edf30af966ad1a0e'


def register(path,device):
    meta=json.loads((path/'outposts.json').read_bytes())
    if (meta['digest']!=DIGEST or meta['shape']!=[6,240,11,16] or
            meta['groups']!=['ga25an','ga25fr','ga25fg','ga25dr','ga25dg','ga25er']):
        raise ValueError('wrong sample')
    x=torch.tensor(unpack(path,'outposts',meta['shape'],DIGEST),device=device)
    charges=inputs(path,device)[3][:,1:]
    if not torch.equal(x[:3,...,:2],charges[...,12:14]):
        raise ValueError('different outpost invoices')
    if (x[:3,...,11:13]>charges[...,18:21:2]).any():
        raise ValueError('an unpriced refund inferred')
    return x


def evidence(x):
    due,choice,days=x[...,13:16].unbind(-1)
    if ((choice>due)|(choice<0)|(days<choice)|(days>30*choice)).any():
        raise ValueError('inconsistent observation clocks')
    offer=torch.zeros_like(x[...,:8])
    # strange_worlds.3045.b plus its common after-effect. Without the
    # independent station and civilization markers infer neither leg.
    offer[...,1]=500*S*choice
    offer[...,2]=-500*S*choice
    claims=torch.zeros_like(offer)
    claims[...,4:6]=x[...,2:4]
    extra=torch.zeros_like(claims)
    extra[...,2]=x[...,11]
    extra[...,4]=x[...,12]
    return offer,claims,extra


def revised(path,device):
    x=register(path,device)
    gift,claims,extra=evidence(x)
    payments,actual,valid=conditioned(path,device)
    base=payments+confirmed(path,device)[0][:3]+gift[:3]
    return base+claims[:3]+extra[:3],actual,valid


def report(path,device='cuda'):
    x=register(path,device)
    gift,claims,extra=evidence(x)
    payments,actual,valid=conditioned(path,device)
    base=payments+confirmed(path,device)[0][:3]
    post=base+gift[:3]+claims[:3]+extra[:3]
    prior=actual-bound(base,KEYS)
    gap=actual-bound(post,KEYS)
    bad=(gap.abs()>S)&valid
    witness=(base!=post)&valid
    shifted=[]
    for i in (-1,1):
        delta=torch.roll(post-base,i,1)
        delta[:,0 if i>0 else -1]=0
        shifted.append(int(((delta!=0)&(prior==delta)&valid).sum()))
    record,stocks,start,_,_,_=packs(path,device)
    event=gift[:5].any(-1)
    # Direct witness for both legs of the exchange. No active sale or
    # construction payment for those resources in the identified month.
    net=stocks[...,:8]-start-stocks[...,8:16]
    external_check=external(path,device,gift[3:5,...,:2])
    return dict(before=summary(actual,base,valid),after=summary(actual,post,valid),
                by_resource=bad.sum((0,1,2)).tolist(),changes=metrics(gap,witness),
                shifted=shifted,affected=witness.sum((0,1,2)).tolist(),
                worse=int(((gap.abs()>prior.abs())&valid).sum()),counts=x[...,4:11].sum((1,2)).tolist(),
                event=(x[...,14]>0).nonzero().tolist(),before_event=net[event][:,1:3].tolist(),
                predicted_event=gift[:5][event][:,1:3].tolist(),additional=external_check,
                remaining=torch.cat((bad.nonzero(),gap[bad][:,None]),1).tolist())
