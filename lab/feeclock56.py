"""Collect only the resource planning clock for months with a changing quoted tariff."""
from hashlib import sha256
import json
import lzma
import re
import numpy as np
from .marketdepth56 import history,CASES,source,write
from .expenses55 import block,table


def planning_day(country):
    times=re.findall(rb'"(\d+)\.(\d+)\.(\d+)"',block(country,b'last_valid_resource_targets'))
    dates=[tuple(map(int,p)) for p in times if int(p[0])]
    if not dates:
        raise ValueError('missing planning date')
    day=max(dates)[2]
    if not 1<=day<=30:
        raise ValueError('invalid planning day')
    return day


def collect(node,checks,out):
    meta=json.loads((out/'depth.json').read_bytes())
    groups=CASES+((None,'ga25er'),)
    if [k for _,k in groups]!=meta['groups']:
        raise ValueError('market groups changed')
    a,n,j,d=meta['shape']
    raw=lzma.decompress((out/'depth.xz').read_bytes())
    arr=np.frombuffer(raw,dtype='<i8').reshape(d,a,j,n).transpose(1,3,2,0).cumsum(1)
    if sha256(arr.tobytes()).hexdigest()!=meta['digest']:
        raise ValueError('quotes changed')
    volume=np.diff(arr[...,:22],axis=1)
    buys,sales=np.split(volume,2,axis=-1)
    bid,ask=np.split(arr[...,33:],2,axis=-1)
    denom=(bid+ask).clip(min=1)
    rates=((bid-ask)*100+denom//2)//denom
    switched=((np.diff(rates,axis=1)!=0)&((buys+sales)>0)).any(-1)
    rows=[]
    for a,t,j in np.argwhere(switched).tolist():
        ids,jobs=history(node,checks,groups[a][1],groups[a][0],out)
        start,end=[table(source(job),b'country')[ids[j]] for job in jobs[t:t+2]]
        discount=b'"tr_mercantile_insider_trading"'
        fresh=(discount not in block(start,b'traditions') and discount in block(end,b'traditions'))
        rows.append([a,t,j,planning_day(start),planning_day(end),int(fresh)])
    write(out/'feeclock.json',json.dumps(rows).encode())
    return rows
