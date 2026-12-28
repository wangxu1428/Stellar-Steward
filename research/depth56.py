"""Market coverage across the five paired controls and a sixth independent time series."""
import json
import torch
from .quotes56 import fees,clear_volume,ALL_LOTS
from .score56 import unpack
from .joint54 import load,S,metrics
from .settle56 import packs

SERIES='8ceaeb3221d12feb95fd11675e23d1b0fec742cd5321217def7085e3741d9333'


def data(root,device):
    meta=json.loads((root/'depth.json').read_bytes())
    if (meta['digest']!=SERIES or tuple(meta['units'])!=ALL_LOTS or
            meta['groups']!=['ga25an','ga25fr','ga25fg','ga25dr','ga25dg','ga25er']):
        raise ValueError('incompatible market series')
    depth=torch.as_tensor(unpack(root,'depth',meta['shape'],meta['digest']),device=device)
    _,obs,old,v,p,r=packs(root,device)
    volume=depth[...,:22].diff(dim=1)
    level=depth[...,22:33]
    quotes=depth[...,33:55]
    for entry,previous in ((volume,v),(quotes,p)):
        core=torch.cat((entry[:5,...,:5],entry[:5,...,11:16]),-1)
        if not torch.equal(core,previous):
            raise ValueError('base transactions changed')
    if not torch.equal(level[:5,...,:5],r):
        raise ValueError('market state mismatch')
    ext=json.loads((root/'controls.json').read_bytes())['external']
    last=torch.as_tensor(unpack(root,'external',ext['shape'],ext['digest'])[-1:,...,:16],device=device)
    stock=torch.cat((old,torch.cat((old[:1,:1],last[:,:-1,:,:8]),1)))
    observed=torch.cat((obs,last))
    change=observed[...,6]-stock[...,6]-observed[...,14]
    if ((volume>0)&(quotes[:,:-1]<0)).any():
        raise ValueError('unpriced transaction')
    return volume,level,quotes,change


def project(vol,price,book):
    buy,sell=vol.chunk(2,-1)
    bid,ask=price.chunk(2,-1)
    mask=(buy+sell)>0
    payout=(sell*ask-buy*bid)//S
    fee=fees(price)
    value,_=clear_volume(book,vol,fee,15)
    schemes={'legacy':payout[...,:5].sum(-1),'complete':payout.sum(-1),
             'open':clear_volume(book,vol,fee,0)[0],'middle':value,
             'late':clear_volume(book,vol,fee,30)[0],
             'integer_open':clear_volume(book,vol,fee,0,True)[0]}
    return schemes,mask


def summarize(path,device='cuda'):
    vol,level,quotes,actual=data(path,device)
    schemes,mask=project(vol,quotes[:,:-1],level[:,:-1])
    done=mask.any(-1)
    result={}
    for name,idx in (('main',slice(0,3)),('extra',slice(3,5)),('third',slice(5,6))):
        info=dict(orders=int(done[idx].sum()),rare=int(mask[idx,...,5:].any(-1).sum()),
                  counts=mask[idx].sum((0,1,2)).tolist(),all={})
        for k,cost in schemes.items():
            errors=actual[idx]-cost[idx]
            met=metrics(errors,done[idx])
            met['median']=float(errors[done[idx]].abs().median())/S
            met['above100']=int(((errors.abs()>100*S)&done[idx]).sum())
            info['all'][k]=met
        error=actual[idx]-schemes['middle'][idx]
        flags=(error.abs()>100*S)
        info['big']=torch.cat((flags.nonzero(),error[flags][:,None]),1).tolist()
        info['quiet']=metrics(actual[idx],~done[idx])
        result[name]=info
    return result
