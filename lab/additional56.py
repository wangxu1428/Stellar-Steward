"""Separate histories, never used to define the 206-case filters. Lab snapshots only."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from hashlib import sha256
import argparse
import json
from pathlib import Path
import re
import numpy as np
from . import forensic56,scope56,settlement56,expenses55,market54,industry56
from .export53 import fixed
from .windows56 import read_log

ADDITIONAL=('ga25dr','ga25dg')


def snapshot(job):
    item,cids,rows=job
    raw=(item[0],item[1],cids)
    details=forensic56.observations((item,cids))
    ownership=scope56.read((item,cids))
    registry=settlement56.extract((item,cids))
    countries,projects=expenses55.extract(raw)
    volume=market54.counters((*raw,item[2]=='2200.01.01'))
    sectors=industry56.monthly((item,cids,rows))
    return details,ownership,registry,countries,projects,np.array(volume,dtype='<i8'),sectors


def opening_trace(home,tag,roster,dates):
    marker=rb'SSTTRACE\|'+tag.encode()+rb'_c(\d+)\|(\d+)\.(\d+)\.(\d+)\|move\|([^|]+)\|([^|]+)\|'
    result={}
    for seat,y,m,d,energy,unity in re.findall(marker,(home/'logs/game.log').read_bytes()):
        cid=roster[int(seat)]['country_id']
        t=(int(y)-2200)*12+int(m)-1
        if not 0<=t<240:
            continue
        row=dates[t]['rows'][str(cid)]['stock']
        if (t,cid) in result:
            raise ValueError('duplicate movement')
        result[t,cid]=[int(d),fixed(row['energy'])-fixed(energy.decode()),fixed(row['unity'])-fixed(unity.decode())]
    return result


def confirm_zero(home,tag,plan,dates):
    missing=[(t,cid,key) for t,row in enumerate(dates) for cid,r in row['rows'].items()
             for key in industry56.BASKET if key in r['net'] and key not in r['stock']]
    if not missing:
        return []
    data,_=read_log(home/'logs/game.log',tag)
    ids=[r['country_id'] for r in plan['panel']]
    for t,cid,key in missing:
        seat=ids.index(int(cid))
        k=industry56.BASKET.index(key)
        actual=data[2200*12+t,seat]
        entry=dates[t]['rows'][cid]
        if actual[k]!=0 or actual[k+8]!=fixed(entry['net'][key]):
            raise ValueError('unverified sparse stock')
        entry['stock'][key]=0
    return missing


def export(node,checks,tag,workers):
    ids,dates,jobs=forensic56.series(node,checks,tag,tag)
    home=node/'profiles'/tag
    plan=json.loads((home/'plan.json').read_bytes())
    print('confirmed zero stock',confirm_zero(home,tag,plan,dates),flush=True)
    trace=opening_trace(home,tag,plan['panel'],dates)
    old=None
    history=[]
    sectors=[]
    seen,ordered,processes=set(),set(),set()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        tasks=[(job,ids,t['rows']) for job,t in zip(jobs,dates,strict=True)]
        for i,s in enumerate(pool.map(snapshot,tasks)):
            det,control,reg,countries,items,volume,sector=s
            sectors.append(sector)
            if old is not None:
                fees={cid:Counter() for cid in ids}
                orbital={cid:Counter() for cid in ids}
                terra={cid:Counter() for cid in ids}
                for key in items.keys()-seen:
                    fees[key[0]].update(items[key][0])
                for cid in ids:
                    orders=countries[cid][0]
                    for key in orders.keys()-ordered:
                        orbital[cid].update(orders[key])
                for key in reg[1].keys()-processes:
                    if key[0] in terra:
                        terra[key[0]].update(reg[1][key])
                diff=volume-old[5]
                if np.any(diff<0):
                    raise ValueError('counter reset')
                frame=[]
                for j,cid in enumerate(ids):
                    a=old[0][0][cid]
                    b=det[0][cid]
                    left,right=[dates[k]['rows'][str(cid)] for k in [i-1,i]]
                    args=[v['queues']['projects'] for v in (left,right)]
                    refunds=forensic56.exits(a,b,old[0][1],*args,cid)
                    neu=scope56.transitions(cid,old[1],control,*args)
                    triggered=int(b['confidence'] is not None and not a['confidence'])
                    debuff=sum(days>=329 and a['ops'].get(uid,0)<days for uid,days in b['ops'].items())
                    k1,k2=old[2][0][cid][1:]
                    day,de,du=trace.get((i-1,cid),(0,0,0))
                    row=[]
                    for key in ('energy','minerals'):
                        row.extend([fixed(left['stock'][key]),fixed(right['stock'][key]),fixed(right['net'][key]),
                                    fees[cid][key],orbital[cid][key],terra[cid][key]])
                    row.extend((diff[0,j,:2]-diff[1,j,:2]).tolist())
                    row.extend([*neu,reg[0][cid][0],k1,k2,countries[cid][3][2],
                                day,de,du,refunds[2],debuff,triggered,*a['income'][:2]])
                    frame.append(row)
                history.append(frame)
            seen.update(items)
            processes.update(reg[1])
            for cid in ids:
                ordered.update(countries[cid][0])
            old=s
            if i%60==0:
                print(tag,i,flush=True)
    return np.asarray(history,dtype='<i8'),np.asarray(sectors,dtype='<i8')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for key in ('node','checks','destination'):
        ap.add_argument(key,type=Path)
    ap.add_argument('--workers',type=int,default=3)
    ap.add_argument('--tags',nargs='+',choices=ADDITIONAL,default=ADDITIONAL)
    args=ap.parse_args()
    for tag in args.tags:
        results=export(args.node,args.checks,tag,args.workers)
        for name,x in zip(('evidence','sectors'),results,strict=True):
            payload=industry56.pack(x[None])
            with (args.destination/(tag+'_'+name+'.xz')).open('xb') as f:
                f.write(payload)
            print(tag,name,x.shape,len(payload),sha256(x.tobytes()).hexdigest(),flush=True)
