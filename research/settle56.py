"""Checks on five archived histories. Never feeds observed volumes to a policy."""
import json
import torch
from .score56 import unpack
from .joint54 import load,S,metrics,KEYS
from .production56 import inputs
from .industrial56 import start
from .quotes56 import fees,clear_volume,decay,LOT

EVIDENCE='fcaf9fe1299fb45bd0c09d92ef832e3e7c11a083ce7130f668711c91ab76574c'


def evidence(root,device):
    meta=json.loads((root/'receipts.json').read_bytes())
    if tuple(meta['arms'])!=('ga25an','ga25fr','ga25fg','ga25dr','ga25dg') or meta['digest']!=EVIDENCE:
        raise ValueError('wrong receipt archive')
    values=unpack(root,'receipts',meta['shape'],meta['digest'])
    return torch.as_tensor(values,device=device),torch.tensor(meta['initial'],device=device)


def packs(path,device):
    records,first=evidence(path,device)
    a,v,p,_=load(path)
    archives=json.loads((path/'controls.json').read_bytes())['external']
    raw=unpack(path,'external',archives['shape'],archives['digest'])
    a,v,p,control=[torch.as_tensor(t,device=device) for t in (a,v,p,raw[:2])]
    obs=torch.cat((a[:,1:,:,:16],control[...,:16]))
    opening=inputs(start(path,'main')['empires'],device)
    old=torch.cat((opening.stock[None,None].expand(5,1,-1,-1),obs[:,:-1,:,:8]),1)
    volumes=records[...,16:26]
    quotes=torch.cat((first[:,None,:,5:],records[...,26:]),1)
    rates=torch.cat((first[:,None,:,:5],records[...,11:16]),1)
    if not torch.equal(quotes[:3],p) or not torch.equal(volumes[:3],v.diff(dim=1)):
        raise ValueError('price or volume dates')
    return records,obs,old,volumes,quotes,rates


def price_effect(path,device='cuda'):
    records,obs,old,vol,quotes,level=packs(path,device)
    initial=level[:,:-1]
    final=level[:,1:]
    before=quotes[:,:-1]
    buy,sell=before.chunk(2,-1)
    rate=fees(before)
    bought,sold=vol.chunk(2,-1)
    active=(bought+sold)>0
    traded=active.any(-1)
    stable=(buy>0)&(sell>0)
    if ((~stable)&active).any() or ((rate[stable]<5)|(rate[stable]>30)).any():
        raise ValueError('unsupported quote')
    realized=obs[...,6]-old[...,6]-obs[...,14]
    fixed=(sold*sell-bought*buy).sum(-1)//S
    result={}
    known=stable&(quotes[:,1:,:,:5]>0)&(quotes[:,1:,:,5:]>0)
    if (realized.abs()>10**11).any():
        raise ValueError('invalid currency')
    for name,sub in [('main',slice(None,3)),('external',slice(3,None))]:
        def metric(error,mask=traded):
            return metrics(error[sub],mask[sub])
        info={'naive':metric(realized-fixed),'outside':metric(realized,~traded),
              'mixed':int(((bought*sold>0).any(-1))[sub].sum()),
              'price_static':metric(final-initial,known&~active),
              'price_relax':metric(final-decay(initial),known&~active)}
        for at in (0,15,30):
            for truncate in (False,True):
                predicted,last=clear_volume(initial,vol,rate,at,truncate)
                key=('floor' if truncate else 'raw')+str(at)
                info[key]=metric(realized-predicted)
                if not truncate:
                    info[key+'_quote']=metric(final-last,known&active)
        cost,terminal=clear_volume(initial,vol,rate,15)
        error=realized-cost
        for idx,label in enumerate(LOT):
            solitary=active[...,idx]&(active.sum(-1)==1)
            info[KEYS[idx]]=metric(error,solitary)
        result[name]=info
    return result


def consumer(path,device='cuda'):
    records,obs,old,vol,quotes,level=packs(path,device)
    a=load(path)[0]
    # Only the main panel has the corresponding complete commitment audit.
    goods=torch.as_tensor(a[:,1:,:,31],device=device)
    trade=vol[:3,...,3]-vol[:3,...,8]
    right=obs[:3,...,3]
    known=right>=0
    raw=old[:3,...,3]+obs[:3,...,11]+trade-goods
    prices=records[:3,...,5:7]
    equal=prices[...,0]==prices[...,1]
    fee=torch.where(equal,prices[...,0],0)
    prior=right-raw.clamp_min(0)
    after=right-(raw-fee).clamp_min(0)
    valid=(fee>0)&known
    return dict(count=int(valid.sum()),prior=metrics(prior,known),after=metrics(after,known),
                explained=int((valid&(prior==-fee)).sum()),changed=int((~equal).sum()),
                worsened=int(((after.abs()>prior.abs())&known).sum()),
                displaced=[int(((prior[:,1:]==-fee[:,:-1])&valid[:,:-1]).sum()),
                           int(((prior[:,:-1]==-fee[:,1:])&valid[:,1:]).sum())])
