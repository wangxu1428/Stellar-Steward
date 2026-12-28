"""Verify the coverage of every quoted internal-market resource, including strategic goods."""
from concurrent.futures import ThreadPoolExecutor
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import numpy as np
from .forensic56 import source,series
from .industry56 import pack
from .market54 import ITEMS,INDEX,fixed
from .expenses55 import amount,block
from .receipts56 import CASES
from .windows56 import roster,write,STARTS,plan

NAMES=ITEMS+('volatile_motes','exotic_gases','rare_crystals','sr_living_metal','sr_zro','sr_dark_matter')
INDEXES=INDEX+tuple(range(11,17))
UNITS=(100,100,100,50,25,10,10,10,5,5,5)


def read_market(data,ids,first=False):
    m=data.split(b'\nmarket=\n{',1)[1].split(b'\n}',1)[0]
    out=np.zeros((len(ids),3,len(NAMES)),dtype='<i8')
    members=list(map(int,block(m,b'id').split()))
    if not members and first and b'resources_bought=' not in m and b'resources_sold=' not in m:
        return out
    if not set(ids)<=set(members) or len(members)!=len(set(members)):
        raise ValueError('market roster')
    for d,k in enumerate((b'resources_bought',b'resources_sold')):
        table=block(m,k)
        entries=re.findall(rb'country=(\d+)\s+amount=\s*\{([^{}]*)\}',table)
        if len(entries)!=table.count(b'country='):
            raise ValueError('incomplete transactions')
        visited=set()
        for index,numbers in entries:
            cid=members[int(index)]
            if cid in visited:
                raise ValueError('duplicate buyer or seller')
            visited.add(cid)
            if cid not in ids:
                continue
            values=[fixed(v.decode()) for v in numbers.split()]
            if len(values)<17 or any(v!=0 for i,v in enumerate(values) if i not in INDEXES):
                raise ValueError('unsupported resource traded')
            out[ids.index(cid),d]=[values[i] for i in INDEXES]
    rates=block(m,b'internal_market_fluctuations')
    pairs=re.findall(rb'country=(\d+)\s+resources=\s*\{([^{}]*)\}',rates)
    if len(pairs)!=rates.count(b'country='):
        raise ValueError('fluctuation table')
    for index,fields in pairs:
        if int(index) not in ids:
            continue
        data=amount(fields)
        if data.keys()-set(NAMES):
            raise ValueError('unknown market deviation')
        out[ids.index(int(index)),2]=[data.get(k,0) for k in NAMES]
    return out


def quotes(text,tag):
    key=None
    values={}
    token='|1|'+tag+'_c'
    for line in text.splitlines():
        if token not in line or ('SSTROW' not in line and 'SSTALT' not in line):
            continue
        seat,_,kind,*items=line.split(token,1)[1].strip().split('|')
        if kind=='BEGIN':
            key=int(seat),items[0]
        elif kind=='P' and items[0] in NAMES:
            if key is None or key[0]!=int(seat):
                raise ValueError('undated quote')
            name=(*key,items[0])
            price=tuple(fixed(v) if v!='NA' else -1 for v in items[1:3])
            if len(price)!=2 or price!=values.setdefault(name,price):
                raise ValueError('price source conflict')
    return values


def history(node,checks,tag,artifact,out):
    home=node/'profiles'/tag
    if artifact is not None:
        ids,_,jobs=series(node,checks,artifact,tag)
        return ids,jobs
    if plan(node,tag)['params']['baseline']!=STARTS[0]:
        raise ValueError('holdout seed')
    jobs=[(node/'seeds'/(STARTS[0]+'.sav'),STARTS[0],'2200.01.01')]
    for t in range(1,241):
        date=f'{2200+t//12}.{t%12+1:02d}.01'
        path=home/'monthly'/('autosave_'+date+'.sav')
        jobs.append((path,sha256(path.read_bytes()).hexdigest(),date))
    aggregate=sha256(''.join(x[1] for x in jobs[1:]).encode()).hexdigest()
    if aggregate!=json.loads((out/'controls.json').read_bytes())[tag]['saves']:
        raise ValueError('holdout changed')
    return sorted(roster(node,tag)),jobs


def export(node,checks,out):
    panels=[]
    groups=CASES+((None,'ga25er'),)
    for artifact,tag in groups:
        ids,jobs=history(node,checks,tag,artifact,out)
        places=roster(node,tag)
        path=node/'profiles'/tag/'logs/game.log'
        prices=quotes(path.read_text(encoding='utf-8'),tag)
        raw=[]
        def one(job):
            return read_market(source(job),ids,job[2]=='2200.01.01')
        with ThreadPoolExecutor(max_workers=3) as pool:
            for job,counters in zip(jobs,pool.map(one,jobs),strict=True):
                table=[]
                for j,cid in enumerate(ids):
                    p=[prices[places.index(cid),job[2],k] for k in NAMES]
                    table.append(np.concatenate([counters[j],np.asarray(p).T],0).reshape(-1))
                raw.append(table)
        panel=np.array(raw,dtype='<i8')
        if np.any(np.diff(panel[:,:,:22],axis=0)<0):
            raise ValueError('counter rollback')
        panels.append(panel)
        print(tag,len(raw),flush=True)
    data=np.stack(panels)
    meta=dict(groups=[tag for _,tag in groups],shape=data.shape,goods=NAMES,units=UNITS,
              digest=sha256(data.tobytes()).hexdigest())
    write(out/'depth.xz',pack(data))
    write(out/'depth.json',json.dumps(meta,indent=1).encode())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('node','checks','out'):
        p.add_argument(k,type=Path)
    args=p.parse_args()
    export(args.node,args.checks,args.out)
