"""Independent evidence for orbital exits, population, timed decisions and market prices."""
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import numpy as np
from .expenses55 import amount,block,table,fixed
from .forensic56 import source,series,ARMS
from .industry56 import pack
from .market54 import ITEMS,counters,stamps
from .scope56 import get_id
from .settlement56 import movement
from .windows56 import roster,write

CASES=ARMS+(('ga25dr','ga25dr'),('ga25dg','ga25dg'))
LIMITS=(1000,2000,3000,4000,5000,6000,7000,8500,10000)
FIELDS=('reassigned','abandoned','evade','derived','reported','luxury_start','luxury_end',
        'luxury_decisions','fresh_pop','restarted','active_rivals')


def orders(c,fleets):
    ids=set(map(int,re.findall(rb'\bfleet=(\d+)',block(c,b'owned_fleets'))))
    jobs={}
    avoid=set()
    for fid in ids:
        f=fleets[fid]
        if b'evade_hostiles_order=' in block(f,b'current_order'):
            avoid.add(fid)
        for row in re.finditer(rb'(?m)^(\t+)build_orbital_station_order=\n\1\{\n(.*?)^\1\}',f,re.S):
            action=row[2]
            place=block(action,b'deposit_holder')
            if get_id(place,b'type')!=0:
                continue
            target=get_id(place,b'id')
            order=get_id(action,b'order_id')
            charge=amount(block(action,b'resources')).get('minerals',0)
            if target is None or order is None or charge<=0:
                continue
            unborn=bool(re.search(rb'^\t+progress=0$',action,re.M)) and b'in_progress=no' in action
            jobs[fid,order,target]=(charge,unborn)
    return ids,jobs,avoid


def migration(entries):
    moves=sorted((x for x in entries if x),key=lambda x:x[0])
    if len(moves)!=2:
        return 0,0
    (n,x,a),(m,y,b)=moves
    if a and b and m>0 and m==-n and y==-x and 1<=y<=100:
        return y,m
    return 0,0


def levels(text,ids):
    market=text.split(b'\nmarket=\n{',1)[1].split(b'\n}',1)[0]
    obj=block(market,b'internal_market_fluctuations')
    found={}
    for match in re.finditer(rb'\bcountry=(\d+)\s+resources=\s*\{([^{}]*)\}',obj):
        cid=int(match[1])
        if cid in found:
            raise ValueError('duplicate local price')
        found[cid]=amount(match[2])
    if obj.count(b'country=')!=len(found):
        raise ValueError('incomplete local market parse')
    return [[found.get(cid,{}).get(k,0) for k in ITEMS] for cid in ids]


def snapshot(arg):
    job,ids=arg
    s=source(job)
    part=s.split(b'\nplanets=\n{',1)[1].split(b'\n}\n',1)[0]
    places=set()
    stations=set()
    luxuries={}
    for m in re.finditer(rb'\n\t\t(\d+)=\n\t\t\{\n(.*?)\n\t\t\}',part,re.S):
        p=int(m[1])
        body=m[2]
        places.add(p)
        if b'shipclass_orbital_station=' in body:
            stations.add(p)
        if b'planet_luxuries_boost' in body:
            hit=re.search(rb'modifier="planet_luxuries_boost(?:_fow)?"\s+days=(\d+)',body)
            if hit:
                luxuries[p]=int(hit[1])
    countries=table(s,b'country')
    planets=table(s,b'colony')
    fleets=table(s,b'fleet')
    members={}
    for cid in ids:
        c=countries[cid]
        colonies={}
        moves=[]
        for k in map(int,block(c,b'owned_planets').split()):
            colony=planets[k]
            p=get_id(block(colony,b'carrier'),b'reference')
            if p not in places:
                raise ValueError('unknown colony location')
            population=get_id(colony,b'num_pops')
            colonies[p]=(k,population,luxuries.get(p,0))
            moves.append(movement(colony))
        members[cid]=(orders(c,fleets),colonies,migration(moves))
    vol=counters((job[0],job[1],ids,job[2]=='2200.01.01'))
    return members,places,stations,levels(s,ids),np.concatenate(vol,axis=-1)


def receipt(old,new,cid):
    (fleets,earlier,_),worlds,_=old[0][cid]
    (active,later,escape),current,(actual,nominal)=new[0][cid]
    changed=aborted=evaded=restarted=rivals=0
    for key,(price,unstarted) in earlier.items():
        fid,uid,p=key
        if not unstarted or key in later or fid not in active:
            continue
        if p not in old[1] or p not in new[1] or p in old[2] or p in new[2]:
            continue
        if fid in escape:
            evaded+=price
        elif any(job[2]==p and job not in earlier for job in later):
            changed+=price
        else:
            aborted+=price
        restarted+=int(any(job[0]==fid and job not in earlier for job in later))
        rivals+=int(any(job[2]==p and job!=key for job in earlier))
    lo=hi=count=fresh=0
    for p,(cid1,after,days) in current.items():
        previous=worlds.get(p)
        if not previous or previous[0]!=cid1:
            fresh+=1
            continue
        _,before,old_days=previous
        if days<=old_days or days<3569 or before is None or after is None:
            continue
        lo+=(1+bisect_right(LIMITS,before))*100*100000
        hi+=(1+bisect_right(LIMITS,after))*100*100000
        count+=1
    return [changed,aborted,evaded,actual,nominal,lo,hi,count,fresh,restarted,rivals]


def export(node,checks,out,workers):
    batches=[]
    initial=[]
    for artifact,tag in CASES:
        ids,events,jobs=series(node,checks,artifact,tag)
        order=roster(node,tag)
        prices=stamps(tag,(node/'profiles'/tag/'logs/game.log').read_text(encoding='utf-8'))
        before=None
        records=[]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for i,after in enumerate(pool.map(snapshot,((job,ids) for job in jobs))):
                def quote(cid):
                    quotes=[prices.get((order.index(cid),events[i]['date'],k),(-1,-1)) for k in ITEMS]
                    return [q[side] for side in range(2) for q in quotes]
                if before is None:
                    initial.append([v+quote(cid) for v,cid in zip(after[3],ids,strict=True)])
                else:
                    diff=after[4]-before[4]
                    if np.any(diff<0):
                        raise ValueError('volume reset')
                    records.append([receipt(before,after,cid)+after[3][j]+diff[j].tolist()+quote(cid)
                                    for j,cid in enumerate(ids)])
                before=after
        print(tag,len(records),flush=True)
        batches.append(records)
    x=np.array(batches,dtype='<i8')
    first=np.asarray(initial,dtype='<i8')
    meta=dict(arms=[v for _,v in CASES],fields=FIELDS,shape=x.shape,initial=first.tolist(),
              digest=sha256(x.tobytes()).hexdigest())
    write(out/'receipts.xz',pack(x))
    write(out/'receipts.json',json.dumps(meta,separators=(',',':')).encode())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('node','checks','out'):
        p.add_argument(arg,type=Path)
    p.add_argument('--workers',type=int,default=3)
    a=p.parse_args()
    export(a.node,a.checks,a.out,a.workers)
