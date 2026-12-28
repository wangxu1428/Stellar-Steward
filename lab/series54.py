"""Export numeric history from sealed lab panels. Do not open player directories."""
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
from .queues24 import _table
from .export53 import fixed

BASKET=('energy','minerals','food','consumer_goods','alloys','influence','trade','unity')
OCCUPATIONS=(('technician','technician_drone'),('miner','mining_drone'),('farmer','agri_drone'),
             ('artisan',),('foundry','fabricator'),('civilian',),
             ('physicist','calculator_physicist','biologist','calculator_biologist',
              'engineer','calculator_engineer'))
ARMS=(('native-detail','ga25an'),('ga25fr','ga25fr'),('ga25fg','ga25fg'))


def commitments(entry):
    path,expected=entry
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=expected:
        raise ValueError('source changed: '+path.name)
    with ZipFile(BytesIO(raw)) as z:
        text=z.read('gamestate')
    mark=b'\nconstruction=\n{\n'
    i=text.index(mark)+len(mark)
    body=text[i:text.index(b'\n}\n',i)+1].decode()
    items={}
    for ident,section in _table(body,'items'):
        payer=re.search(r'^\t{4}paying_country=(\d+)$',section,re.M)
        if not payer:
            continue
        block=re.search(r'^\t{4}resources=\n\t{4}\{\n(.*?)^\t{4}\}',section,re.M|re.S)
        cost={}
        if block:
            for row in block[1].splitlines():
                key,num=row.strip().split('=')
                if key in cost:
                    raise ValueError('duplicate item price')
                cost[key]=fixed(num)
        items[ident]=(int(payer[1]),cost,block is not None)
    return items


def people(record):
    planets=record['jobs']['planets']
    if not planets or any(p['by_kind'] is None for p in planets):
        return [-1]*(len(OCCUPATIONS)+1)
    kinds=Counter()
    for p in planets:
        for name,job in p['by_kind'].items():
            kinds[name]+=job['assigned']
    return [sum(kinds.values())]+[sum(kinds[k] for k in group) for group in OCCUPATIONS]


def export_arm(node,checks,artifact,tag):
    data=json.loads((checks/(artifact+'-months25.json')).read_bytes())
    ts=data['months']
    if data['run']!=tag or len(ts)!=241:
        raise ValueError('not a twenty-year arm')
    panel=sorted(map(int,ts[0]['rows']))
    if len(panel)!=11:
        raise ValueError('country count')
    items=[]
    for i,t in enumerate(ts):
        date=f'{2200+i//12}.{i%12+1:02d}.01'
        if date!=t['date'] or sorted(map(int,t['rows']))!=panel:
            raise ValueError('panel changed')
        path=(node/'profiles'/tag/'monthly'/('autosave_'+date+'.sav')
              if i else node/'seeds'/(t['digest']+'.sav'))
        items.append((path,t['digest']))
    history=[]
    prior={}
    seen=set()
    audit=Counter()
    with ThreadPoolExecutor(max_workers=3) as workers:
        for i,(t,bills) in enumerate(zip(ts,workers.map(commitments,items),strict=True)):
            spent={cid:Counter() for cid in panel}
            missing=Counter()
            for uid,(payer,price,known) in bills.items():
                if payer not in spent or uid in seen or not i:
                    continue
                if not known:
                    missing[payer]+=1
                for key in BASKET:
                    spent[payer][key]+=price.get(key,0)
                audit['appearances']+=1
                audit['unpriced']+=int(not known)
            # First observation is evidence of a commitment, not its debit date.
            seen.update(bills)
            frame=[]
            current={}
            for cid in panel:
                r=t['rows'][str(cid)]
                if (set(BASKET)-r['stock'].keys()) != (set(BASKET)-r['net'].keys()):
                    raise ValueError('one-sided missing budget')
                # -1 in the nonnegative stock field masks both fields downstream.
                audit['masked_budgets']+=len(set(BASKET)-r['stock'].keys())
                cols=[fixed(r[k][name]) if name in r[k] else (-1 if k=='stock' else 0)
                      for k in ('stock','net') for name in BASKET]
                jobs=people(r)
                audit['unknown_population']+=int(jobs[0]<0)
                sites=ready=unknown=0
                for proj in r['queues']['projects']:
                    if proj['queue_type']!='planet':
                        continue
                    sites+=1
                    key=(cid,proj['queue'],proj['id'],proj['subject'])
                    done=proj['progress']
                    needed=proj['needed']
                    current[key]=done
                    prev=prior.get(key)
                    if proj['position']==0 and done is not None and prev is not None and needed is not None:
                        ready+=int(0<done-prev and done<needed<=done+(done-prev))
                    elif proj['position']==0:
                        unknown+=1
                frame.append(cols+jobs+[sites,ready,unknown,missing[cid]]+[spent[cid][k] for k in BASKET])
            prior=current
            history.append(frame)
    return np.asarray(history,dtype='<i8'),dict(audit,seed=ts[0]['digest'],run=tag,controller=data['controller'])


def pack(array):
    # Lossless, delta encoded along time. Little-endian record layout.
    x=array.copy()
    x[:,1:]=np.diff(array,axis=1)
    x=x.transpose(3,0,2,1).copy()
    return lzma.compress(x.tobytes(),preset=4)


def exits(checks):
    """Evaluation labels only. A disappearance can also be a cancellation."""
    result=[]
    for artifact,tag in ARMS:
        data=json.loads((checks/(artifact+'-months25.json')).read_bytes())
        if data['run']!=tag:
            raise ValueError('arm mismatch')
        rows=data['months']
        def projects(t,cid):
            return {(p['queue'],p['id'],p['subject']):p['position']
                    for p in t['rows'][cid]['queues']['projects'] if p['queue_type']=='planet'}
        arm=[]
        for a,b in zip(rows,rows[1:]):
            frame=[]
            for cid in sorted(a['rows'],key=int):
                start,end=projects(a,cid),projects(b,cid)
                if sum(p['queue_type']=='planet' for p in a['rows'][cid]['queues']['projects'])!=len(start):
                    raise ValueError('duplicate queue id')
                frame.append([sum(start[k]==0 for k in start.keys()-end.keys()),
                              len(start.keys()-end.keys()),len(end.keys()-start.keys())])
            arm.append(frame)
        result.append(arm)
    return np.asarray(result,dtype='<i8')


def main():
    ap=argparse.ArgumentParser()
    for key in ('node','checks','dest'):
        ap.add_argument(key,type=Path)
    a=ap.parse_args()
    a.dest.mkdir(exist_ok=False)
    manifests=[]
    for k,arm in enumerate(ARMS):
        x,desc=export_arm(a.node,a.checks,*arm)
        packed=pack(x[None])
        with (a.dest/f'panel{k}.xz').open('xb') as f:
            f.write(packed)
        row=dict(desc,shape=x.shape,bytes=len(packed),sha=sha256(x.tobytes()).hexdigest())
        manifests.append(row)
        print(k,row,flush=True)
    with (a.dest/'manifest.json').open('x') as f:
        json.dump(manifests,f,indent=2)
    with (a.dest/'exits.xz').open('xb') as f:
        f.write(lzma.compress(exits(a.checks).tobytes()))


if __name__=='__main__':
    main()
