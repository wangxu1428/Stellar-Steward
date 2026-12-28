"""Read-only receipts for special events and abandoned capital projects.

Neither opening nor closing stocks are inspected here. All owner, item, world and
mission identities stay local. Export only month indices and aggregate amounts.
"""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import numpy as np
from .marketdepth56 import CASES,history
from .forensic56 import source,flag
from .expenses55 import table,block,amount,fixed
from .queues24 import _table
from .scope56 import get_id
from .windows56 import write
from .industry56 import pack

NAMES=('paid_alloys','paid_influence','outpost_cancel_alloys','outpost_cancel_influence',
       'evade','replaced','retired','occupied','unfinished','complete','lost_ship',
       'reissued_food','lost_hull_alloys','event_due','event_choice','event_days')
SENTINEL=4294967295


def observer(country,fleets,colonies,others):
    due={}
    for m in re.finditer(rb'(?m)^(\t+)delayed_event=\n\1\{\n(.*?)^\1\}',country,re.S):
        line=m[2]
        if b'event="strange_worlds.3045"' not in line:
            continue
        who=get_id(block(line,b'scope'),b'id')
        targets={name:int(k) for k,name in re.findall(
            rb'saved_event_target=\s*\{\s*type=\w+\s+id=(\d+)[^{}]*?name="(\w+)"',line)}
        nation=targets[b'pre_ftl_country']
        colony=targets[b'pre_ftl_planet']
        if who!=targets[b'observing_country'] or colony not in others[nation]:
            raise ValueError('incorrect observation target')
        planet=get_id(block(colonies[colony],b'carrier'),b'reference')
        if (who,nation,planet) in due:
            raise ValueError('repeated observation')
        due[who,nation,planet]=get_id(line,b'days')
    proof={}
    for fid,f in fleets.items():
        if b'crate_expectation_production=' not in f:
            continue
        stamp=re.search(rb'\bcrate_expectation_production=(\d+)',block(f,b'flags'))
        if b'ship_class=shipclass_observation_station' not in f or not stamp:
            raise ValueError('different station type')
        planet=get_id(block(f,b'orbit'),b'planet')
        if planet is None:
            raise ValueError('unlocated observation station')
        proof[fid]=(planet,int(stamp[1]))
    return due,proof


def orders(owned,fleets):
    result={}
    evade=set()
    for fid in owned:
        f=fleets[fid]
        if b'evade_hostiles_order=' in block(f,b'current_order'):
            evade.add(fid)
        for m in re.finditer(rb'(?m)^(\t+)build_orbital_station_order=\n\1\{\n(.*?)^\1\}',f,re.S):
            row=m[2]
            if b'class=shipclass_starbase\n' not in row:
                continue
            target=block(row,b'deposit_holder')
            key=fid,get_id(row,b'order_id'),get_id(target,b'id')
            price=amount(block(row,b'resources'))
            if not price.get('alloys'):
                continue
            if None in key or get_id(target,b'type')!=0:
                raise ValueError('non-planetary target')
            idle=b'in_progress=no' in row and b'progress=0\n' in row
            result[key]=price['alloys'],price.get('influence',0),idle
    return result,evade


def construction(s,ids):
    text=s.split(b'\nconstruction=\n{\n',1)[1].split(b'\n}\n',1)[0].decode()+'\n'
    work={cid:{} for cid in ids}
    for uid,row in _table(text,'items'):
        c=row.encode()
        owner=get_id(c,b'paying_country')
        if owner not in work:
            continue
        cost=amount(block(c,b'resources'))
        if not (cost.get('food') or cost.get('alloys')):
            continue
        k=get_id(c,b'queue')
        progress=fixed((re.search(rb'\bprogress=([\d.]+)',c) or [0,b'0'])[1].decode())
        needed=fixed((re.search(rb'\bprogress_needed=([\d.]+)',c) or [0,b'0'])[1].decode())
        building=re.search(rb'\bbuildable_planet_building=\s*\{(.*?)\}',c,re.S)
        kind=re.search(rb'"([^"]+)"',building[1]) if building else None
        hull=get_id(block(c,b'ship_design_implementation'),b'design') if b'buildable_ship=' in c else None
        work[owner][uid]=(k,kind[1] if kind else None,hull,progress,needed,
                          cost.get('food',0),cost.get('alloys',0))
    return work


def collect(job,ids,s=None):
    if s is None:
        s=source(job)
    countries=table(s,b'country')
    fleets=table(s,b'fleet')
    members={}
    for cid in ids:
        owned=set(map(int,re.findall(rb'\bfleet=(\d+)',block(countries[cid],b'owned_fleets'))))
        members[cid]=(*orders(owned,fleets),owned)
    bases={}
    manager=s.split(b'\nstarbase_mgr=\n{',1)[1].split(b'\n}\n',1)[0]
    stations={int(k):int(ship) for k,ship in re.findall(
        rb'\n\t\t(\d+)=\n\t\t\{\n(?:(?!\n\t\t\}).)*?\n\t\t\tstation=(\d+)\n',manager,re.S)}
    ships=s.split(b'\nships=\n{',1)[1].split(b'\n}\n',1)[0]
    # Stations with auras have a variable-length prefix. Stay inside the
    # record and read the fleet field at the ship's own scope.
    needed=set(stations.values())
    assignment={}
    chunks=re.split(rb'\n\t(\d+)=\n\t\{\n',ships)
    for i in range(1,len(chunks),2):
        if int(chunks[i]) in needed:
            match=re.search(rb'^\t\tfleet=(\d+)$',chunks[i+1],re.M)
            if match:
                assignment[int(chunks[i])]=int(match[1])
    for k,ship in stations.items():
        if ship not in assignment:
            raise ValueError('station not linked to a fleet')
        bases[k]=assignment[ship]
    systems={}
    for obj in table(s,b'galactic_object').values():
        established=tuple(bases[k] for k in map(int,block(obj,b'starbases').split()) if k!=SENTINEL)
        for planet in re.findall(rb'^\t\tplanet=(\d+)$',obj,re.M):
            systems[int(planet)]=established
    event={}
    proof={}
    stamps={}
    if b'strange_worlds.3045' in s or b'crate_expectation_production=' in s:
        others={cid:set(map(int,block(c,b'owned_planets').split())) for cid,c in countries.items()}
        colonies=table(s,b'colony')
        for cid in ids:
            row=block(countries[cid],b'standard_event_module')
            if b'strange_worlds.3045' in row:
                marks,_=observer(row,{},colonies,others)
                if any(k[0]!=cid for k in marks):
                    raise ValueError('mismatched observer')
                event.update(marks)
        _,proof=observer(b'',fleets,colonies,others)
        for cid,c in countries.items():
            value=flag(c,b'trigger_canceled_service')
            if value:
                stamps[cid]=int(value)
    designs=Counter(map(int,re.findall(rb'\bship_design_implementation=\s*\{\s*design=(\d+)',ships)))
    return members,systems,event,proof,stamps,construction(s,ids),designs


def difference(old,new,cid,seen):
    prior,now=old[0][cid][0],new[0][cid][0]
    out=[0]*len(NAMES)
    for order in now.keys()-prior.keys():
        if order in seen:
            continue
        a,i,_=now[order]
        out[0]+=a
        out[1]+=i
    seen.update(now)
    for (fid,uid,p) in prior.keys()-now.keys():
        a,i,idle=prior[fid,uid,p]
        if p not in old[1] or p not in new[1]:
            raise ValueError('system inventory missing')
        available=new[0][cid][2]
        if fid not in available:
            out[10]+=1
        elif old[1][p] or any(fleet in available for fleet in new[1][p]):
            out[9]+=1
        else:
            out[2]+=a
            out[3]+=i
            if new[1][p]:
                out[7]+=1
            elif not idle:
                out[8]+=1
            else:
                repeated=any(x[0]==fid and x not in prior for x in now)
                out[4 if fid in new[0][cid][1] else (5 if repeated else 6)]+=1
    earlier,later=old[5][cid],new[5][cid]
    for uid in earlier.keys()-later.keys():
        queue,building,design,progress,needed,food,alloys=earlier[uid]
        if needed<=0 or progress*2>=needed:
            continue
        if food and building and progress==0:
            for other in later.keys()-earlier.keys():
                q,kind,_,amount_now,work,payment,_=later[other]
                if (q,kind,work,payment)==(queue,building,needed,food) and amount_now>=0:
                    out[11]+=food
                    break
        if design is not None and not old[6][design] and not new[6][design]:
            out[12]+=alloys
    for key,days in old[2].items():
        who,nation,planet=key
        if who!=cid or not 0<days<=30 or key in new[2]:
            continue
        out[13]+=1
        stamp=new[4].get(nation)
        if not stamp or nation in old[4]:
            continue
        valid=[fid for fid in new[3].keys()-old[3].keys()
               if new[3][fid]==(planet,stamp) and fid in new[0][cid][2]]
        if len(valid)==1:
            out[14]+=1
            out[15]+=days
    return out


def export(node,checks,out):
    data=[]
    groups=CASES+((None,'ga25er'),)
    with ThreadPoolExecutor(max_workers=3) as pool:
        for artifact,tag in groups:
            ids,jobs=history(node,checks,tag,artifact,out)
            seen={i:set() for i in ids}
            last=None
            rows=[]
            for cur in pool.map(lambda arg:collect(arg,ids),jobs):
                if last is not None:
                    rows.append([difference(last,cur,i,seen[i]) for i in ids])
                else:
                    for i in ids:
                        seen[i].update(cur[0][i][0])
                last=cur
            data.append(rows)
            print(tag,len(rows),flush=True)
    x=np.array(data,dtype='<i8')
    meta=dict(shape=x.shape,digest=sha256(x.tobytes()).hexdigest(),fields=NAMES,groups=[t for _,t in groups])
    write(out/'outposts.xz',pack(x))
    write(out/'outposts.json',json.dumps(meta,separators=(',',':')).encode())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('node','checks','out'):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    export(a.node,a.checks,a.out)
