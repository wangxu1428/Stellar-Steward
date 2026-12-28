"""Private 4.6.2 history extractor. No resource residuals are used in event selection."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
import lzma
from pathlib import Path
import re
from zipfile import ZipFile
import numpy as np
from .expenses55 import block,table,amount
from .queues24 import _table
from .series54 import ARMS

MATERIALS=('energy','minerals')


def source(job):
    path,digest,date=job
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=digest:
        raise ValueError('changed archive')
    with ZipFile(BytesIO(raw)) as z:
        text=z.read('gamestate')
    if b'v4.6.2"' not in text[:80] or re.search(rb'^date=\s*"([\d.]+)"',text,re.M)[1].decode()!=date:
        raise ValueError('date or version')
    return text


def series(node,checks,artifact,tag):
    archive=json.loads((checks/(artifact+'-months25.json')).read_bytes())
    dates=archive['months']
    ids=sorted(map(int,dates[0]['rows']))
    if len(ids)!=11 or len(dates)!=241 or archive['run']!=tag:
        raise ValueError('history')
    jobs=[]
    for i,t in enumerate(dates):
        if sorted(map(int,t['rows']))!=ids or t['date']!=f'{2200+i//12}.{i%12+1:02d}.01':
            raise ValueError('panel discontinuity')
        path=(node/'profiles'/tag/'monthly'/('autosave_'+t['date']+'.sav')
              if i else node/'seeds'/(t['digest']+'.sav'))
        jobs.append((path,t['digest'],t['date']))
    return ids,dates,jobs


def flag(c,key):
    m=re.search(rb'^\t{3}'+key+rb'=(.*)$',block(c,b'flags'),re.M)
    return None if m is None else (m[1] or block(block(c,b'flags'),key))


def facilities(s):
    """Count installed assets rather than inferring that a vanished item completed."""
    districts,buildings=[table(s,k) for k in (b'districts',b'buildings')]
    result={}
    for uid,row in table(s,b'colony').items():
        loc=re.search(rb'\breference=(\d+)',block(row,b'carrier'))
        if not loc:
            continue
        assets=Counter()
        for name,by_id in [(b'districts',districts),(b'buildings_cache',buildings)]:
            for item in map(int,block(row,name).split()):
                if item not in by_id:
                    continue
                obj=by_id[item]
                kind=re.search(rb'^\t\ttype="(\w+)"',obj,re.M)
                level=re.search(rb'^\t\tlevel=(\d+)',obj,re.M)
                if kind:
                    assets[kind[1].decode()]+=int(level[1]) if level else 1
        result[uid]=(int(loc[1]),assets)
    return result


def observations(arg):
    job,ids=arg
    s=source(job)
    countries=table(s,b'country')
    sites=facilities(s)
    body=s.split(b'\nconstruction=\n{\n',1)[1].split(b'\n}\n',1)[0].decode()+'\n'
    bills={uid:amount(block(row.encode(),b'resources')) for uid,row in _table(body,'items')}
    networks=table(s,b'spy_networks')
    spies={}
    for uid,row in networks.items():
        owner=re.search(rb'^\t\towner=(\d+)',row,re.M)
        if not owner:
            continue
        mod=re.search(rb'modifier="spynetwork_auxiliaries_lost"\s+days=(\d+)',row)
        if mod:
            spies.setdefault(int(owner[1]),{})[uid]=int(mod[1])
    planets=s.split(b'\nplanets=\n{',1)[1].split(b'\n}\n',1)[0]
    planet=block(planets,b'planet')
    markers={}
    # Planet records have a large, nested body; visit only records with an anomaly.
    for row in re.finditer(rb'\n\t\t(\d+)=\n\t\t\{\n(.*?)\n\t\t\}',planet,re.S):
        category=re.search(rb'^\t{3}anomaly="(\w+)"',row[2],re.M)
        if category:
            markers[int(row[1])]=category[1].decode()
    out={}
    for cid in ids:
        c=countries[cid]
        colonies={sites[k][0]:(k,sites[k][1]) for k in map(int,block(c,b'controlled_colonies').split()) if k in sites}
        anomalies=set(map(int,block(block(c,b'events'),b'anomalies').split()))
        income=[]
        for field in [b'last_month',b'current_month']:
            data=block(block(block(c,b'budget'),field),b'income')
            total=Counter()
            for k in re.findall(rb'^\t{5}(\w+)=',data,re.M):
                total.update(amount(block(data,k)))
            income.extend(total[k] for k in MATERIALS)
        out[cid]=dict(colonies=colonies,anomalies=anomalies,ops=spies.get(cid,{}),
                      confidence=flag(c,b'recent_op_confidence_wavers'),income=income)
    return out,bills,markers


def exits(before,after,bills,projects,next_projects,cid):
    """Candidate refunds at increasing evidence levels. Only a receipt proves a credit."""
    def identity(p):
        return tuple(p[k] for k in ('payer','queue_type','queue','id','kind','subject','planet_id'))
    new={identity(p) for p in next_projects}
    fronts={p['queue'] for p in projects if p['position']==0 and identity(p) in new}
    values=[0]*4
    for p in projects:
        key=identity(p)
        if key in new or p['payer']!=cid or p['queue_type']!='planet':
            continue
        charge=bills.get(p['id'],{}).get('minerals',0)
        if not charge or p['progress'] is None or not p['needed'] or p['progress']*2>=p['needed']:
            continue
        values[0]+=charge
        if p['kind'] not in ('district','planet_building','planet_upgrade_building') or not p['subject']:
            continue
        old=before['colonies'].get(p['planet_id'])
        current=after['colonies'].get(p['planet_id'])
        if not old or not current or old[0]!=current[0]:
            continue
        item=p['subject']
        if current[1][item]!=old[1][item]:
            continue
        values[1]+=charge
        if p['position']>0 and p['progress']==0:
            values[2]+=charge
            if p['queue'] in fronts:
                values[3]+=charge
    return values


def export_arm(node,checks,artifact,tag,workers):
    ids,dates,jobs=series(node,checks,artifact,tag)
    result=[]
    categories=Counter()
    last=None
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for t,snap in enumerate(pool.map(observations,((job,ids) for job in jobs))):
            if last is not None:
                out=[]
                for cid in ids:
                    before,after=last[0][cid],snap[0][cid]
                    prior=before['anomalies']-after['anomalies']
                    cats=[last[2].get(k,'unknown') for k in prior if k not in snap[2]]
                    categories.update(cats)
                    lump=cats.count('AIANOM_LUMP_CAT')
                    debuff=sum(days>=329 and before['ops'].get(uid,0)<days
                               for uid,days in after['ops'].items())
                    triggered=int(after['confidence'] is not None and not before['confidence'])
                    projects=[d['rows'][str(cid)]['queues']['projects'] for d in dates[t-1:t+1]]
                    prices=exits(before,after,last[1],*projects,cid)
                    out.append([*prices,len(cats),lump,debuff,triggered,
                                *(before['income'] if lump or debuff or triggered else [0]*4)])
                result.append(out)
            last=snap
    print(tag,dict(categories.most_common(10)),flush=True)
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for k in ('node','checks','output'):
        ap.add_argument(k,type=Path)
    ap.add_argument('--workers',type=int,default=3)
    a=ap.parse_args()
    x=np.array([export_arm(a.node,a.checks,*arm,a.workers) for arm in ARMS],dtype='<i8')
    blob=lzma.compress(x.transpose(3,0,2,1).copy().tobytes())
    with a.output.open('xb') as f:
        f.write(blob)
    print(x.shape,len(blob),sha256(blob).hexdigest())
