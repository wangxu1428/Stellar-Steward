"""Real lab joins for order distance, edicts, operations and new claims.

No treasury columns, empire names, raw scripts or map topology leave the reader.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import numpy as np
from .doctrine56 import serving
from .forensic56 import series,source
from .returns56 import collect
from .scope56 import get_id
from .industry56 import pack
from .expenses55 import table,block
from .marketdepth56 import CASES
from .windows56 import write

FIELDS=('outposts','prior_distance','current_distance','new_alloy','new_influence',
        'campaigns','edict_base','prior_size','current_size','spiritualist','edict_unknown',
        'operations','surveillance','prior_skill','current_skill','prior_tradition',
        'new_claims','affected_systems','unreachable','operation_other')


def costs(node):
    text=(node/'bin/common/edicts/00_edicts.txt').read_text('utf-8-sig')
    tiers=dict(re.findall(r'(?m)^(@Edict\dCost)\s*=\s*(\d+)',text))
    out={}
    for name,item in re.findall(r'(?ms)^(\w+)\s*=\s*\{(.*?)^\}',text):
        m=re.search(r'\bcost\s*=\s*\{([^{}]*)\}',item)
        if not m or 'edict_size_effect' not in m[1]:
            continue
        tier=re.search(r'\bunity\s*=\s*(@Edict\dCost)',m[1])
        if tier:
            out[name.encode()]=int(tiers[tier[1]])
    if out.get(b'map_the_stars')!=10 or out.get(b'research_subsidies')!=30:
        raise ValueError('invalid edict table')
    return out


def steps(graph,owned,start):
    horizon={start}
    visited=set()
    distance=0
    while horizon:
        if horizon&owned:
            return distance
        visited.update(horizon)
        horizon={other for k in horizon for other in graph[k]}-visited
        distance+=1
    return -1


def active(s,ids):
    networks=table(s,b'spy_networks')
    raw=s.split(b'\nespionage_operations=\n{',1)[1].split(b'\n}',1)[0]
    results={cid:{} for cid in ids}
    for match in re.finditer(rb'\n\t\t(\d+)=\n\t\t\{\n(.*?)\n\t\t\}',raw,re.S):
        uid,obj=int(match[1]),match[2]
        network=get_id(obj,b'spy_network')
        owner=get_id(networks[network],b'owner')
        if owner not in results:
            continue
        kind=re.search(rb'^\t\t\ttype="(\w+)"',obj,re.M)
        if not kind:
            raise ValueError('untyped operation')
        results[owner][uid,network,kind[1]]=kind[1]
    return results


def snapshot(arg):
    job,ids=arg
    s=source(job)
    states,systems=collect(job,ids,s)[:2]
    adjacency={}
    owned={cid:set() for cid in ids}
    location={}
    claims={cid:{} for cid in ids}
    for system,obj in table(s,b'galactic_object').items():
        adjacency[system]=set(map(int,re.findall(rb'\bto=(\d+)',block(obj,b'hyperlane'))))
        planets=list(map(int,re.findall(rb'^\t\tplanet=(\d+)$',obj,re.M)))
        for planet in planets:
            location[planet]=system
        if planets and systems[planets[0]]:
            for cid in ids:
                if states[cid][2].intersection(systems[planets[0]]):
                    owned[cid].add(system)
        for m in re.finditer(rb'owner=(\d+)[^{}]*?\bclaims=(\d+)',block(obj,b'claims')):
            cid=int(m[1])
            if cid in claims:
                claims[cid][system]=int(m[2])
    members={}
    operations=active(s,ids)
    for cid,c,traits in serving(s,ids):
        edicts=set(re.findall(rb'^\s*edict="(\w+)"',c,re.M))
        skill=5*traits['leader_trait_spycraft']+10*traits['leader_trait_spycraft_2']
        tradition=int(b'"tr_subterfuge_adopt"' in block(c,b'traditions'))
        spiritualist=sum(i for i,k in enumerate((b'',b'ethic_spiritualist',b'ethic_fanatic_spiritualist',
                         b'ethic_absolute_spiritualist')) if k and k in block(c,b'ethos'))
        size=get_id(c,b'empire_size')
        orders=states[cid][0]
        if size is None:
            raise ValueError('size unavailable')
        members[cid]=(owned[cid],orders,edicts,size,spiritualist,skill,tradition,
                      claims[cid],operations[cid])
    return members,adjacency,location


def receipts(before,after,cid,seen,policy,other):
    old,new=before[0][cid],after[0][cid]
    fresh=new[1].keys()-seen
    seen.update(new[1])
    initial=last=metal=charge=unknown=0
    for key in fresh:
        alloy,influence,_=new[1][key]
        metal+=alloy
        charge+=influence
        first=steps(before[1],old[0],before[2][key[2]])
        latest=steps(after[1],new[0],after[2][key[2]])
        if first<1 or latest<1:
            unknown+=1
        initial+=first
        last+=latest
    enacted=new[2]-old[2]
    due=sum(policy.get(k,0) for k in enacted)
    missed=[k for k in enacted if k not in policy]
    added=new[8].keys()-old[8].keys()
    gather=sum(k[-1]==b'operation_gather_information' for k in added)
    other.update(k.decode() for k in missed)
    other.update(k[-1].decode() for k in added if k[-1]!=b'operation_gather_information')
    claims=[v-old[7].get(k,0) for k,v in new[7].items() if v>old[7].get(k,0)]
    return [len(fresh),initial,last,metal,charge,len(enacted),due,old[3],new[3],old[4],len(missed),
            len(added),gather,old[5],new[5],old[6],sum(claims),len(claims),unknown,len(added)-gather]


def stance(arg):
    job,ids=arg
    nations=table(source(job),b'country')
    return [int(bool(re.search(rb'selected="diplo_stance_cooperative(?:_nomad)?"',
                               block(nations[cid],b'active_policies')))) for cid in ids]


def supplementary(node,checks,out):
    import lzma
    meta=json.loads((out/'civic.json').read_bytes())
    a,n,s,f=meta['shape']
    packed=lzma.decompress((out/'civic.xz').read_bytes())
    x=np.frombuffer(packed,dtype='<i8').reshape(f,a,s,n).transpose(1,3,2,0).cumsum(1)
    if sha256(x.tobytes()).hexdigest()!=meta['digest']:
        raise ValueError('operation scope changed')
    selects=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for arm,(artifact,tag) in enumerate(CASES):
            ids,_,jobs=series(node,checks,artifact,tag)
            steps=sorted(set(t for t,j in np.argwhere(x[arm,...,11]>0)))
            prior=list(pool.map(stance,((jobs[t],ids) for t in steps)))
            for t,row in zip(steps,prior,strict=True):
                for j in np.flatnonzero(x[arm,t,:,11]):
                    selects.append([arm,int(t),int(j),row[j]])
    write(out/'stances.json',json.dumps(selects,separators=(',',':')).encode())


def export(node,checks,out):
    data=[]
    policy=costs(node)
    other=Counter()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for artifact,tag in CASES:
            ids,_,jobs=series(node,checks,artifact,tag)
            seen={i:set() for i in ids}
            rows=[]
            last=None
            for cur in pool.map(snapshot,((job,ids) for job in jobs)):
                if last is not None:
                    rows.append([receipts(last,cur,i,seen[i],policy,other) for i in ids])
                else:
                    for i in ids:
                        seen[i].update(cur[0][i][1])
                last=cur
            data.append(rows)
            print(tag,len(rows),flush=True)
    x=np.asarray(data,dtype='<i8')
    print('unpriced',dict(other))
    meta=dict(shape=x.shape,fields=FIELDS,digest=sha256(x.tobytes()).hexdigest())
    write(out/'civic.xz',pack(x))
    write(out/'civic.json',json.dumps(meta,separators=(',',':')).encode())
    supplementary(node,checks,out)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('node','checks','out'):
        p.add_argument(key,type=Path)
    a=p.parse_args()
    export(a.node,a.checks,a.out)
