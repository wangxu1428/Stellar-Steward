"""Recover the exact historical exception cohort before applying any new evidence."""
import hashlib
from pathlib import Path
import torch
from .joint54 import S, KEYS, load, acts, bound, metrics


def baseline(a,v,p):
    market,known=acts(v,p)
    if not known.all():
        raise ValueError('unpriced trades')
    start=a[:,:-1,:,:8]
    target=a[:,1:,:,:8]
    valid=(start>=0)&(target>=0)
    gross=start+a[:,1:,:,8:16]+market-a[:,1:,:,28:36]
    original=target-bound(gross,KEYS)
    return original,gross,valid,target


def fingerprint(err,valid):
    select=valid[...,:2]&(err[...,:2].abs()>S)
    counts=select.sum((0,1,2)).tolist()
    if counts!=[1468,1798]:
        raise ArithmeticError('unexpected reference distribution')
    indices=select.nonzero()
    values=err[...,:2][select]
    raw=torch.cat((indices,values[:,None]),1).cpu().numpy().astype('<i8').tobytes()
    return hashlib.sha256(raw).hexdigest()


def summarize(xs,device):
    a,v,p,_=[torch.from_numpy(x).to(device) for x in xs]
    err,_,valid,_=baseline(a,v,p)
    return dict(digest=fingerprint(err,valid),summary=metrics(err,valid),
                resources={k:metrics(err[...,i],valid[...,i]) for i,k in enumerate(KEYS)})
