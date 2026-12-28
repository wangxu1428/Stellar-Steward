"""Attribute previously charged starts, keeping colony ships outside military totals."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import lzma
from pathlib import Path
import re
import numpy as np
from .series54 import BASKET,ARMS
from .forensic56 import source,series
from .expenses55 import block,amount,fixed,_table
from .industry56 import pack
from .windows56 import write

SOURCES=('surface','fleet','colony_ship','support_ship','starbase','army','other')
MILITARY={'corvette','frigate','destroyer','cruiser','battleship','titan'}


def classify(row,kind,designs):
    if kind=='colony_ship':
        return 2,'colony_ship'
    if kind=='ship':
        design=re.search(rb'\bdesign=(\d+)',row)
        if not design:
            return 6,'unknown_design'
        prefix=b'\n\t'+design[1]+b'=\n\t{'
        offset=designs.find(prefix)
        if offset<0:
            return 6,'unknown_design'
        end=designs.index(b'\n\t}',offset)
        hull=re.search(rb'\bship_size="(\w+)"',designs[offset:end])
        if not hull:
            return 6,'unknown_design'
        ship=hull[1].decode()
        if ship in MILITARY:
            return 1,ship
        if ship=='colonizer':
            return 2,ship
        return (3 if ship in {'constructor','science'} else 6),ship
    if kind.startswith('starbase_'):
        return 4,kind
    if kind in {'district','zone','planet_building','planet_upgrade_building','clear_deposit_blocker'}:
        return 0,kind
    return (5 if kind=='army' else 6),kind


def read(job):
    s=source(job)
    body=s.split(b'\nconstruction=\n{\n')[1].split(b'\n}\n',1)[0].decode()+'\n'
    designs=s.split(b'\nship_design=\n{',1)[1].split(b'\n}\n',1)[0]
    items={}
    for uid,raw in _table(body,'items'):
        info=dict(re.findall(r'^\t{4}(\w+)=([^\n]*)$',raw,re.M))
        if 'paying_country' not in info:
            continue
        kind=next(k.removeprefix('buildable_') for k in info if k.startswith('buildable_'))
        row=raw.encode()
        sector,subtype=classify(row,kind,designs)
        price=amount(block(row,b'resources'))
        if uid in items:
            raise ValueError('duplicate active contract')
        items[uid]=(int(info['paying_country']),sector,subtype,fixed(info.get('progress_needed','0')),
                    [price.get(k,0) for k in BASKET])
    return items


def export(node,checks,out):
    stats=Counter()
    terms=Counter()
    x=np.zeros((len(ARMS),241,11,len(SOURCES),9),dtype='<i8')
    for a,keys in enumerate(ARMS):
        ids,_,tasks=series(node,checks,*keys)
        seen=set()
        with ThreadPoolExecutor(max_workers=3) as pool:
            for t,items in enumerate(pool.map(read,tasks)):
                for uid in items.keys()-seen:
                    payer,sector,subtype,duration,price=items[uid]
                    if t==0 or payer not in ids:
                        continue
                    stats[subtype]+=1
                    terms[(subtype,duration,*price)]+=1
                    x[a,t,ids.index(payer),sector]+=[1,*price]
                seen.update(items)
        raw=lzma.decompress((out/f'panel{a}.xz').read_bytes())
        truth=np.frombuffer(raw,dtype='<i8').reshape(36,11,241).transpose(2,1,0).cumsum(0)
        if not np.array_equal(x[a,...,1:].sum(-2),truth[...,28:36]):
            raise ValueError('attribution does not reproduce original commitments')
        print(keys[1],int(x[a,...,0].sum()),flush=True)
    flat=x.reshape(3,241,11,-1)
    write(out/'contracts.xz',pack(flat))
    meta=dict(counts=stats,shape=x.shape,sectors=SOURCES,sha=sha256(x.tobytes()).hexdigest(),
              terms=[[list(k),v] for k,v in terms.most_common()])
    write(out/'contracts.json',json.dumps(meta).encode())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('node','checks','out'):
        p.add_argument(arg,type=Path)
    a=p.parse_args()
    export(a.node,a.checks,a.out)
