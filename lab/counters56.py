"""Read independent branch counters, spy timers and reward bases without consulting residuals."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import numpy as np
from .marketdepth56 import history,CASES
from .forensic56 import flag,source
from .industry56 import RES,pack
from .expenses55 import table,block,fixed
from .windows56 import write

SCHOOLS=('energy','mineral','physics','society','engineering')
ETHICS=('xenophile','xenophobe','pacifist','spiritualist','egalitarian','gestalt_consciousness')


def branch_counts(country):
    # Use the top-level country variables. Nested ship naming variables can
    # otherwise hide all the event counters in the same record.
    entries=re.findall(rb'^\t\tvariables=\n\t\t\{\n(.*?)^\t\t\}',country,re.M|re.S)
    if len(entries)>1:
        raise ValueError('ambiguous country variables')
    raw=entries[0] if entries else b''
    matches=re.findall(rb'^\t\t\taianom_(\w+)_lump(\d+)=(\d+)$',raw,re.M)
    values={(k.decode(),int(t)):int(n) for k,t,n in matches}
    if len(values)!=len(matches) or len(values)!=raw.count(b'_lump'):
        raise ValueError('counter encoding')
    if any(k not in SCHOOLS or not 1<=t<=4 for k,t in values):
        raise ValueError('new anomaly tier')
    return [values.get((k,t),0) for k in SCHOOLS for t in range(1,5)]


def durations(s):
    networks=table(s,b'spy_networks')
    periods={}
    for row in networks.values():
        owner=re.search(rb'^\t\towner=(\d+)',row,re.M)
        if owner:
            for days in re.findall(rb'modifier="spynetwork_auxiliaries_lost"\s+days=(\d+)',row):
                periods.setdefault(int(owner[1]),[]).append(int(days))
    return periods


def timers(country,lost):
    raw=flag(country,b'recent_op_confidence_wavers')
    m=re.search(rb'flag_days=(\d+)',raw or b'')
    days=int(m[1]) if m else 0
    # First option activates both timers together. A second option can set
    # the same modifier with a five-day delay. Preserve ambiguous cases.
    age=1000-days
    same=sum(360-n==age for n in lost)
    later=sum(360-n==age-5 for n in lost)
    fresh=sum(0<=360-n<30 for n in lost)
    return [days,same,later,fresh]


def snapshot(job,ids):
    s=source(job)
    nations=table(s,b'country')
    lost=durations(s)
    frame=[]
    for cid in ids:
        c=nations[cid]
        lagged=block(block(block(c,b'budget'),b'last_month'),b'income')
        income=[sum(fixed(x.decode()) for x in re.findall(rb'^\t{6}'+k.encode()+rb'=(-?[\d.]+)$',lagged,re.M))
                for k in RES]
        ethos=block(c,b'ethos')
        eligibility=[int(k.encode() in ethos) for k in ETHICS]
        first=int(flag(c,b'first_colony') is not None)
        frame.append(branch_counts(c)+timers(c,lost.get(cid,[]))+[first]+eligibility+income)
    return frame


def sparse(frame):
    """Keep payment bases only before an independently observed trigger."""
    rows=frame.copy()
    rise=np.diff(rows[:,:,:,:20],axis=1)
    if (rise<0).any():
        raise ValueError('negative counter difference')
    marker=np.zeros(frame.shape[:3],dtype=bool)
    marker[:,:-1]=((rise>0).any(-1)|(np.diff(rows[...,24],axis=1)>0)|
                   ((rows[:,1:,:,20]>0)&(rows[:,:-1,:,20]==0)))
    rows[...,31:]*=marker[...,None]
    return rows


def compact(out):
    meta=json.loads((out/'counters.json').read_bytes())
    import lzma
    a,n,b,f=meta['shape']
    data=np.frombuffer(lzma.decompress((out/'counters.xz').read_bytes()),dtype='<i8')
    x=data.reshape(f,a,b,n).transpose(1,3,2,0).cumsum(1)
    if sha256(x.tobytes()).hexdigest()!=meta['digest']:
        raise ValueError('wrong dense archive')
    kept=sparse(x)
    meta['dense_digest']=meta['digest']
    meta['digest']=sha256(kept.tobytes()).hexdigest()
    write(out/'tiers.xz',pack(kept))
    write(out/'tiers.json',json.dumps(meta).encode())


def export(node,checks,out):
    data=[]
    groups=CASES+((None,'ga25er'),)
    with ThreadPoolExecutor(max_workers=3) as pool:
        for artifact,tag in groups:
            ids,jobs=history(node,checks,tag,artifact,out)
            record=np.asarray(list(pool.map(lambda job:snapshot(job,ids),jobs)),dtype='<i8')
            resets=int((np.diff(record[:,:,:20],axis=0)<0).sum())
            print(tag,len(record),'counter resets',resets,flush=True)
            data.append(record)
    x=np.stack(data)
    meta=dict(arms=[tag for _,tag in groups],shape=x.shape,schools=SCHOOLS,ethics=ETHICS,
              budget=RES,digest=sha256(x.tobytes()).hexdigest())
    write(out/'counters.xz',pack(x))
    write(out/'counters.json',json.dumps(meta).encode())
    compact(out)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for field in ('node','checks','out'):
        p.add_argument(field,type=Path)
    a=p.parse_args()
    export(a.node,a.checks,a.out)
