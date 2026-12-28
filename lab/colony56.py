"""Read option-specific modifiers on newly owned planets for every first-colony flag."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import lzma
import re
import numpy as np
from .marketdepth56 import history,CASES
from .forensic56 import source,flag
from .expenses55 import table,block
from .scope56 import get_id
from .windows56 import write

CHOICES=('materialist','spiritualist','militarist','pacifist','authoritarian','xenophile',
         'xenophobe','egalitarian')
BIOLOGICAL={b'HUM',b'FUN',b'MOL',b'MAM',b'AVI',b'ART',b'REP',b'PLANT'}


def status(s,cid):
    nation=table(s,b'country')[cid]
    cities=table(s,b'colony')
    owned=set(map(int,block(nation,b'owned_planets').split()))
    worlds={get_id(block(cities[u],b'carrier'),b'reference'):u for u in owned}
    planets=s.split(b'\nplanets=\n{',1)[1].split(b'\n}\n',1)[0]
    effects={}
    for p in worlds:
        prefix=b'\n\t\t'+str(p).encode()+b'=\n\t\t{'
        offset=planets.index(prefix)
        row=planets[offset:planets.index(b'\n\t\t}',offset)]
        if get_id(row,b'owner')!=cid:
            raise ValueError('planet owner changed')
        effects[p]=re.findall(rb'modifier="planet_new_colony_(\w+)_attraction"\s+days=(\d+)',row)
    return nation,worlds,effects


def mark(a,b,cid):
    before,prior,old=status(a,cid)
    after,current,new=status(b,cid)
    if flag(before,b'first_colony') is not None or flag(after,b'first_colony') is None:
        raise ValueError('wrong trigger')
    identity=get_id(after,b'founder_species_ref')
    species=table(b,b'species_db')[identity]
    category=re.search(rb'^\t\t(?:class|species_class)="(\w+)"',species,re.M)
    organic=bool(category and category[1] in BIOLOGICAL)
    auth=block(after,b'government')
    hive=b'auth_hive_mind' in auth
    new_planets=current.keys()-prior.keys()
    found=[]
    for p in new_planets:
        if p in old:
            continue
        for k,days in new[p]:
            choice=k.decode()
            if choice not in CHOICES:
                raise ValueError('unknown marker')
            if not 7170<=int(days)<=7200:
                raise ValueError('outside first month')
            found.append([CHOICES.index(choice),int(days)])
    if len(found)>1:
        raise ValueError('multiple possible options')
    selected,duration=found[0] if found else (-1,0)
    if prior.keys()-current.keys():
        raise ValueError('territory also lost during first settlement')
    return [len(new_planets),selected,duration,int(hive),int(organic),len(current)]


def export(node,checks,out):
    meta=json.loads((out/'tiers.json').read_bytes())
    groups=CASES+((None,'ga25er'),)
    a,n,b,f=meta['shape']
    packed=np.frombuffer(lzma.decompress((out/'tiers.xz').read_bytes()),dtype='<i8')
    x=packed.reshape(f,a,b,n).transpose(1,3,2,0).cumsum(1)
    if sha256(x.tobytes()).hexdigest()!=meta['digest']:
        raise ValueError('tier drift')
    result=[]
    for arm,(artifact,tag) in enumerate(groups):
        if meta['arms'][arm]!=tag:
            raise ValueError('mixed identity')
        ids,jobs=history(node,checks,tag,artifact,out)
        changes=np.diff(x[arm,:,:,24],axis=0)
        if np.any(changes<0):
            raise ValueError('first-colony state lost')
        for t,j in np.argwhere(changes==1):
            details=mark(source(jobs[t]),source(jobs[t+1]),ids[j])
            result.append([arm,int(t),int(j),*details])
    write(out/'colonies.json',json.dumps(dict(names=CHOICES,cases=result),separators=(',',':')).encode())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for f in ('node','checks','out'):
        p.add_argument(f,type=Path)
    a=p.parse_args()
    export(a.node,a.checks,a.out)
