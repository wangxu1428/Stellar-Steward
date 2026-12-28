"""Extract terraforming invoices and reconcile migration quantities from colony changes."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import argparse
from hashlib import sha256
import lzma
from pathlib import Path
import re
import numpy as np
from .forensic56 import series,source,ARMS
from .expenses55 import block,table,amount


def movement(row):
    last=block(row,b'last_month_growth_data')
    change=block(last,b'growth_and_size')
    field=block(last,b'current_month_growth_details')
    counts={k:int(v) for k,v in re.findall(rb'key="(\w+)"\s+value=(-?\d+)',field)}
    nominal=counts.get(b'GROWTH_CAT_RESETTLE',0)
    if not nominal:
        return None
    other=sum(v for k,v in counts.items() if k!=b'GROWTH_CAT_RESETTLE')
    start=re.search(rb'month_start_size=(\d+)',change)
    delta=re.search(rb'\bgrowth=(-?\d+)',change)
    current=re.search(rb'^\t\tnum_pops=(\d+)$',row,re.M)
    if not (start and delta and current) or len(counts)!=field.count(b'key='):
        return nominal,0,False
    actual=int(current[1])-int(start[1])
    return nominal,actual-other,actual==int(delta[1])


def reconcile(movements):
    pos=[r for r in movements if r[0]>0]
    neg=[r for r in movements if r[0]<0]
    if len(pos)!=1 or len(neg)!=1 or not pos[0][2] or not neg[0][2]:
        return 0
    incoming,derived,_=pos[0]
    if (neg[0][0]!=-incoming or neg[0][1]!=-derived or abs(incoming-derived)>1
            or not 0<derived<=100):
        return 0
    return derived


def invoices(s):
    if b'terraform_process=' not in s:
        return {}
    planets=block(s.split(b'\nplanets=\n{',1)[1].split(b'\n}\n',1)[0],b'planet')
    out={}
    for m in re.finditer(rb'\n\t\t(\d+)=\n\t\t\{\n(.*?)\n\t\t\}',planets,re.S):
        if b'terraform_process=' not in m[2]:
            continue
        process=block(m[2],b'terraform_process')
        who=re.search(rb'^\t+who=(\d+)$',process,re.M)
        link=re.search(rb'^\t+terraform_link=(\d+)$',process,re.M)
        target=re.search(rb'planet_class="(\w+)"',process)
        if who and target and link:
            key=int(who[1]),int(m[1]),int(link[1]),target[1]
            out[key]=amount(block(process,b'paid'))
    return out


def extract(arg):
    job,ids=arg
    s=source(job)
    countries=table(s,b'country')
    colonies=table(s,b'colony')
    info={}
    for cid in ids:
        c=countries[cid]
        events=[movement(colonies[int(x)]) for x in block(c,b'owned_planets').split()]
        incoming=reconcile([v for v in events if v])
        ethos=block(c,b'ethos')
        info[cid]=[incoming,int(b'xenophile' in ethos),int(b'xenophobe' in ethos)]
    return info,invoices(s)


def export(node,checks,arm):
    ids,dates,jobs=series(node,checks,*arm)
    result=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        seen=set()
        previous=None
        for info,paid in pool.map(extract,((job,ids) for job in jobs)):
            if previous is not None:
                actual={cid:Counter() for cid in ids}
                for key in paid.keys()-seen:
                    if key[0] in actual:
                        actual[key[0]].update(paid[key])
                result.append([[info[cid][0],*previous[cid][1:],actual[cid]['energy'],
                                actual[cid]['minerals']] for cid in ids])
            seen.update(paid)
            previous=info
    print(arm[1],len(result),flush=True)
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for k in ('node','checks','out'):
        ap.add_argument(k,type=Path)
    a=ap.parse_args()
    x=np.array([export(a.node,a.checks,arm) for arm in ARMS],dtype='<i8')
    payload=lzma.compress(x.transpose(3,0,2,1).copy().tobytes())
    with a.out.open('xb') as f:
        f.write(payload)
    print(x.shape,len(payload),sha256(payload).hexdigest())
