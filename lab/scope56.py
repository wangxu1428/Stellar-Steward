"""Verify the owner, controller and installation records independently of the cash outcome."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import argparse
import lzma
from pathlib import Path
import re
import numpy as np
from .forensic56 import series,source,flag,facilities,ARMS
from .expenses55 import table,block,moved,amount
from .queues24 import _table
from .export53 import fixed


def get_id(row,k):
    found=re.search(rb'^\t+'+k+rb'=(\d+)$',row,re.M)
    return int(found[1]) if found else None


def armed(fleets,owned):
    orders={}
    evading=set()
    for fid in map(int,re.findall(rb'\bfleet=(\d+)',block(owned,b'owned_fleets'))):
        f=fleets[fid]
        if b'evade_hostiles_order=' in block(f,b'current_order'):
            evading.add(fid)
        for row in re.finditer(rb'(?m)^(\t+)build_orbital_station_order=\n\1\{\n(.*?)^\1\}',f,re.S):
            order=row[2]
            dest=block(order,b'deposit_holder')
            if get_id(dest,b'type')!=0:
                continue
            uid=get_id(order,b'order_id')
            planet=get_id(dest,b'id')
            charge=amount(block(order,b'resources')).get('minerals',0)
            if (uid is not None and planet is not None and charge>0 and
                    re.search(rb'^\t+progress=0$',order,re.M)):
                orders[fid,uid,planet]=charge
    return orders,evading


def read(arg):
    job,ids=arg
    s=source(job)
    countries=table(s,b'country')
    colonies=table(s,b'colony')
    assets=facilities(s)
    pbody=block(s.split(b'\nplanets=\n{',1)[1].split(b'\n}\n',1)[0],b'planet')
    planets={}
    for m in re.finditer(rb'\n\t\t(\d+)=\n\t\t\{\n(.*?)\n\t\t\}',pbody,re.S):
        kind=re.search(rb'^\t{3}anomaly="(\w+)"',m[2],re.M)
        ref=int(m[1])
        planets[ref]=(get_id(m[2],b'owner'),get_id(m[2],b'controller'),
                      b'shipclass_orbital_station=' in m[2],kind[1] if kind else None)
    body=s.split(b'\nconstruction=\n{\n',1)[1].split(b'\n}\n',1)[0].decode()+'\n'
    prices={uid:amount(block(row.encode(),b'resources')) for uid,row in _table(body,'items')}
    fleets=table(s,b'fleet')
    members={}
    for cid in ids:
        c=countries[cid]
        owned=list(map(int,block(c,b'owned_planets').split()))
        cities={assets[k][0]:(k,assets[k][1]) for k in owned if k in assets}
        if len(cities)!=len(owned) or any(planets[p][0]!=cid for p in cities):
            raise ValueError('ownership mismatch')
        transfers=[moved(colonies[k]) for k in owned]
        income=block(block(block(c,b'budget'),b'last_month'),b'income')
        material=[sum(fixed(v.decode()) for v in re.findall(rb'^\t{6}'+k+rb'=(-?[\d.]+)$',income,re.M))
                  for k in (b'energy',b'minerals')]
        active=set(map(int,block(block(c,b'events'),b'anomalies').split()))
        relevant={p for p in active if planets.get(p,(None,)*4)[3]==b'AIANOM_LUMP_CAT'}
        orders,evading=armed(fleets,c)
        members[cid]=dict(cities=cities,migration=(sum(max(k,0) for k in transfers),
                          sum(max(-k,0) for k in transfers)),lump=relevant,
                          first=flag(c,b'first_colony') is not None,
                          lost=flag(c,b'first_war_lost') is not None,
                          income=material,orders=orders,evading=evading)
    return members,prices,planets


def transitions(cid,prev,now,projects,following):
    before=prev[0][cid]
    end=now[0][cid]
    # Only consider the same physical colony under the same legal owner.
    interrupted=0
    for p in projects:
        if (p['payer']!=cid or p['queue_type']!='planet' or not p['subject'] or
                p['kind'] not in ('district','planet_building','planet_upgrade_building') or
                any(q['id']==p['id'] for q in following)):
            continue
        planet=p['planet_id']
        start,finish=before['cities'].get(planet),end['cities'].get(planet)
        if start is None or finish is None or start[0]!=finish[0]:
            continue
        if (prev[2][planet][1]==cid and now[2][planet][1] not in (cid,None) and
                start[1][p['subject']]==finish[1][p['subject']]):
            interrupted+=prev[1][p['id']].get('minerals',0)
    evaded=0
    for key,charge in before['orders'].items():
        fid,uid,planet=key
        if (key not in end['orders'] and fid in end['evading'] and planet in now[2]
                and planet in prev[2] and not prev[2][planet][2] and not now[2][planet][2]):
            evaded+=charge
    first=int(end['first'] and not before['first'])
    lost=int(end['lost'] and not before['lost'])
    completed=sum(p in now[2] and now[2][p][3] is None for p in before['lump']-end['lump'])
    return [*end['migration'],interrupted,evaded,first,lost,completed,
            *(before['income'] if first or completed else [0,0])]


def extract(node,checks,arm,workers):
    ids,dates,jobs=series(node,checks,*arm)
    history=[]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        prev=None
        for t,now in enumerate(pool.map(read,((job,ids) for job in jobs))):
            if prev:
                month=[]
                for cid in ids:
                    projects=[d['rows'][str(cid)]['queues']['projects'] for d in dates[t-1:t+1]]
                    month.append(transitions(cid,prev,now,*projects))
                history.append(month)
            prev=now
    print(arm[1],len(history),flush=True)
    return history


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for k in ('node','checks','out'):
        ap.add_argument(k,type=Path)
    ap.add_argument('--workers',type=int,default=3)
    args=ap.parse_args()
    x=np.array([extract(args.node,args.checks,arm,args.workers) for arm in ARMS],dtype='<i8')
    payload=lzma.compress(x.transpose(3,0,2,1).copy().tobytes())
    with args.out.open('xb') as f:
        f.write(payload)
    print(x.shape,len(payload),sha256(payload).hexdigest())
