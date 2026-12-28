"""Numerical budget, payroll and carrier evidence for a limited 4.6.2 accounting model."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import lzma
from pathlib import Path
import re
import numpy as np
from .forensic56 import ARMS,series,source
from .series54 import BASKET
from .expenses55 import block,table,amount
from .export53 import fixed

SCIENCE=('physics_research','society_research','engineering_research')
RES=BASKET+SCIENCE
ROLES=(
    ('technician','technician_drone'),('miner','mining_drone'),('farmer','agri_drone'),
    ('artisan',),('foundry','fabricator'),
    ('physicist','biologist','engineer','calculator_physicist','calculator_biologist','calculator_engineer'),
    ('bureaucrat','coordinator'),('trader','logistics_drone'),('civilian','maintenance_drone')
)
SOURCES=(('planet_technician',),('planet_miners',),('planet_farmers',),('planet_artisans',),
         ('planet_metallurgists',),('planet_physicists','planet_biologists','planet_engineers'),
         ('planet_bureaucrats',),('planet_traders',),('planet_civilians','planet_maintenance_drones'))
ROLE_LOOKUP={k:i for i,group in enumerate(SOURCES) for k in group}
SECTORS=('power','mines','farms','artisan','foundry','science','administration','merchant',
         'civilian','other_people','households','ships','orbital','infrastructure','fiscal',
         'trade_policy','logistics','colonies')
FIELDS=('worlds','naval','size','military_ships','population','technicians','miners','farmers',
        'artisans','metallurgists','researchers','bureaucrats','merchants','civilians','others',
        'science_net','research_cg','research_minerals','research_trade','artisan_minerals',
        'foundry_minerals','consumer_output','alloy_output','fleet_energy','fleet_alloys',
        'trade_generated','trade_converted','trade_retained','logistics_trade','orbital_minerals',
        'household_goods','district_energy')
_BUDGET=re.compile(rb'^\t{5}(\w+)=\n\t{5}\{\n((?:\t{6}[^\n]*\n)*)\t{5}\}\n',re.M)
_VAL=re.compile(rb'^\t{6}(\w+)=(-?\d+(?:\.\d+)?)$',re.M)


def group(label):
    if label in ROLE_LOOKUP:
        return ROLE_LOOKUP[label]
    if label=='trade_policy':
        return 15
    if label=='planet_resource_deficit' or label.startswith('logistics_'):
        return 16
    if label=='colonies':
        return 17
    if label.startswith('pop_category_') or label=='planet_pops_traits':
        return 10
    if label in ('ships','ship_components'):
        return 11
    if label.startswith(('station_','orbital_','starbase')):
        return 12
    if label.startswith(('planet_buildings','planet_districts')):
        return 13
    return 9 if label.startswith('planet_') else 14


def ledger(country):
    bucket=block(block(country,b'budget'),b'current_month')
    if not bucket:
        raise ValueError('missing current budget')
    flows=np.zeros((2,len(SECTORS),len(RES)),dtype='<i8')
    mask=set()
    for side,k in enumerate((b'income',b'expenses',b'balance')):
        body=block(bucket,k)
        observed=0
        net=Counter()
        for m in _BUDGET.finditer(body):
            sector=group(m[1].decode())
            for key,num in _VAL.findall(m[2]):
                observed+=1
                name=key.decode()
                if name not in RES:
                    continue
                val=fixed(num.decode())
                mask.add(name)
                if side<2:
                    flows[side,sector,RES.index(name)]+=val
                else:
                    net[name]+=val
        if observed!=body.count(b'\t\t\t\t\t\t') or not observed:
            raise ValueError('partial ledger column '+str(k))
    signed=flows[0].sum(0)-flows[1].sum(0)
    if not np.array_equal(signed,[net[k] for k in RES]):
        raise ValueError('unbalanced ledger')
    return flows,signed,mask


def scalar(c,key):
    m=re.search(rb'^\t\t'+key+rb'=(\d+)$',c,re.M)
    if not m:
        raise ValueError('missing '+key.decode())
    return int(m[1])


def payroll(record):
    colonies=record['planets']
    if not colonies or any(p['by_kind'] is None for p in colonies):
        return [-1]*(len(ROLES)+2)
    occupations=Counter()
    for p in colonies:
        for kind,job in p['by_kind'].items():
            occupations[kind]+=job['assigned']
    roles=[sum(occupations[x] for x in labels) for labels in ROLES]
    total=sum(occupations.values())
    if min(roles)<0 or sum(roles)>total:
        raise ValueError('invalid payroll')
    return [total,*roles,total-sum(roles)]


def measurements(c,flow,net,jobs,military):
    income,expenses=flow
    out=[len(block(c,b'owned_planets').split()),scalar(c,b'used_naval_capacity'),
         scalar(c,b'empire_size'),military,*payroll(jobs),net[8:].sum(),
         expenses[5,3],expenses[5,1],expenses[5,6],expenses[3,1],expenses[4,1],
         income[3,3],income[4,4],expenses[11,0],expenses[11,4],
         income[:,6].sum()-income[15,6],expenses[15,6],income[15,6],expenses[16,6],
         income[12,1],expenses[10,3],expenses[13,0]]
    if len(out)!=len(FIELDS):
        raise ValueError('field mismatch')
    return out


def monthly(job):
    item,ids,rows=job
    cc=table(source(item),b'country')
    out=[]
    for cid in ids:
        c=cc[cid]
        row=rows[str(cid)]
        flow,net,_=ledger(c)
        if not np.array_equal(net,[fixed(row['net'].get(r,0)) for r in RES]):
            raise ValueError('archive net disagrees with source')
        n=sum(len(f['ships']) for f in row['fleet']['fleets'].values())
        out.append(measurements(c,flow,net,row['jobs'],n))
    return out


def export(node,checks,workers):
    result=[]
    for arm in ARMS:
        ids,dates,jobs=series(node,checks,*arm)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            x=list(pool.map(monthly,[(job,ids,row['rows']) for job,row in zip(jobs,dates,strict=True)]))
        result.append(x)
        print(arm[1],len(x),flush=True)
    return np.asarray(result,dtype='<i8')


def pack(a):
    d=a.copy()
    d[:,1:]=np.diff(a,axis=1)
    return lzma.compress(d.transpose(3,0,2,1).copy().tobytes(),preset=4)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for k in ('node','checks','out'):
        ap.add_argument(k,type=Path)
    ap.add_argument('--workers',type=int,default=3)
    args=ap.parse_args()
    x=export(args.node,args.checks,args.workers)
    payload=pack(x)
    with args.out.open('xb') as f:
        f.write(payload)
    print(x.shape,len(payload),sha256(x.tobytes()).hexdigest())
