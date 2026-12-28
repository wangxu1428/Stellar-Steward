"""Export strictly separated opening states and independent historical labels."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import argparse
import json
import lzma
import re
from zipfile import ZipFile
import numpy as np
from .industry56 import RES,SECTORS,FIELDS,BASKET,ledger,measurements,pack,scalar
from .expenses55 import table,block,amount
from .export53 import fixed
from . import jobs24,fleets24
from .forensic56 import source

STARTS=('8308bb22b419f9de649157748db68b76bcc6d4d2de92f5437b15873926428561',
        'b82b4f9467eb93626be5b0d5d17ebfae0c950f92107241d8e9774b49308adde7')
ALTERNATE=('dec18n','dec18r','dec18g')


def plan(node,tag):
    return json.loads((node/'profiles'/tag/'plan.json').read_bytes())


def roster(node,tag):
    ids=[x['country_id'] for x in plan(node,tag)['panel']]
    if len(set(ids))!=len(ids):
        raise ValueError('duplicate slot')
    return ids


def opening(s,ids,witness=None):
    raw=s.decode('utf8')
    cc=table(s,b'country')
    jobs=jobs24.read(raw,ids)
    fleets=fleets24.read(raw,ids)
    output=[]
    for cid in sorted(ids):
        c=cc[cid]
        stock=amount(block(block(c,b'standard_economy_module'),b'resources'))
        flow,net,mask=ledger(c)
        if witness is not None:
            row=witness[ids.index(cid)]
            for index,key in enumerate(BASKET):
                if key not in stock and key in mask and row[index]==0 and net[index]==row[index+8]:
                    stock[key]=0
        if set(BASKET)-mask!=set(BASKET)-stock.keys():
            raise ValueError('one-sided missing budget')
        ships=sum(len(f['ships']) for f in fleets[cid]['fleets'].values())
        info=measurements(c,flow,net,jobs[cid],ships)
        if min(info[:15])<0:
            raise ValueError('unknown opening payroll')
        government=block(c,b'government')
        meta={}
        for k in ('authority','origin'):
            value=re.search(rb'\b'+k.encode()+rb'="(\w+)"',government)[1].decode()
            if not value.startswith(('auth_','origin_')):
                raise ValueError('unexpected label')
            meta[k]=value
        policies=amount(block(c,b'trade_conversions'))
        no=len(re.findall(rb'"tr_\w+"',block(c,b'traditions')))
        output.append(dict(**meta,stock=[stock.get(k,-1) for k in BASKET],
                           net=net.tolist(),cash=flow.tolist(),initial=[int(n) for n in info[:15]],
                           conversion=[policies.get(k,0) for k in BASKET],traditions=no))
    return output


def month(date):
    y,m,d=map(int,date.split('.'))
    if d!=1 or not 1<=m<=12:
        raise ValueError('month boundary')
    return y*12+m-1


def channel(text,tag,prefix):
    marker=prefix+b'|1|'+tag.encode()+b'_c'
    current={}
    results={}
    for line in text.splitlines():
        if marker not in line:
            continue
        seat,mode,raw=line.split(marker,1)[1].split(b'|',2)
        if mode==b'manual':
            continue
        if mode!=b'pulse':
            raise ValueError('unknown observation channel')
        k,*items=raw.decode().split('|')
        seat=int(seat)
        if k=='BEGIN':
            if seat in current:
                raise ValueError('nested pulse')
            current[seat]=(month(items[0]),{},[])
        if seat not in current and prefix==b'SSTALT':
            # An orphaned duplicate can never serve as a dated witness.
            continue
        date,basket,meta=current[seat]
        if k=='R' and items[0] in BASKET:
            if items[0] in basket:
                raise ValueError('duplicate resource')
            values=list(map(fixed,items[1:5]))
            if len(values)!=4 or values[1]!=values[2]-values[3]:
                raise ValueError(('pulse arithmetic',k,items[0],values))
            basket[items[0]]=values
        elif k=='META':
            meta.extend(int(v) for v in items[:2])
        elif k=='END':
            if (date,seat) in results:
                raise ValueError('duplicate pulse')
            if len(meta) not in (0,2):
                raise ValueError('missing context')
            results[date,seat]=basket,meta
            del current[seat]
    if current:
        raise ValueError('open pulse')
    return results


def read_log(path,tag):
    text=path.read_bytes()
    rows=channel(text,tag,b'SSTROW')
    incomplete={key for key,(basket,meta) in rows.items() if len(basket)!=len(BASKET) or not meta}
    other=channel(text,tag,b'SSTALT') if incomplete else {}
    repaired=[]
    results={}
    for key,(basket,meta) in rows.items():
        if key in incomplete:
            mirror,context=other[key]
            if (len(context)!=2 or (meta and meta!=context) or
                    any(mirror.get(k)!=v for k,v in basket.items()) or
                    len(basket)+bool(meta)<len(BASKET)):
                raise ValueError('conflicting duplicate')
            if not meta:
                meta=context
                repaired.append([*key,'META'])
            for resource in sorted(set(BASKET)-basket.keys()):
                basket[resource]=mirror[resource]
                repaired.append([*key,resource])
        results[key]=[*[basket[r][i] for i in (0,1) for r in BASKET],*meta]
    return results,repaired


def collect(logs,year,count,state):
    all_rows=[]
    for ids,series in logs:
        if len(ids)!=len(state):
            raise ValueError('incompatible seat count')
        values=np.full((count,len(ids),18),-1,dtype='<i8')
        for i in range(count):
            for j,cid in enumerate(sorted(ids)):
                row=series.get((12*year+i+1,ids.index(cid)))
                if row is None:
                    continue
                values[i,j]=row
                for k,v in enumerate(state[j]['stock']):
                    if v<0:
                        values[i,j,k]=-1
                        values[i,j,k+8]=0
        all_rows.append(values)
    return np.stack(all_rows)


def write(path,content):
    if path.exists():
        if path.read_bytes()!=content:
            raise ValueError('different output already exists '+path.name)
    else:
        with path.open('xb') as f:
            f.write(content)
    print(path.name,len(content),sha256(content).hexdigest(),flush=True)


def export(node,checks,long,out):
    meta={}
    logs=[]
    info=dict()
    for tag in ALTERNATE:
        ids=roster(node,tag)
        if sorted(ids)!=sorted(roster(node,ALTERNATE[0])) or STARTS[1] not in json.dumps(plan(node,tag)):
            raise ValueError('alternate opening mismatch')
        path=node/'profiles'/tag/'logs/game.log'
        obs,reject=read_log(path,tag)
        logs.append((ids,obs))
        info[tag]=[sha256(path.read_bytes()).hexdigest(),reject]
    stream,repaired=read_log(long/'game.log','ga25dr')
    info['long']=[sha256((long/'game.log').read_bytes()).hexdigest(),repaired]
    save2220=json.loads((checks/'ga25dr-months25.json').read_bytes())['months'][-1]
    snap2240=long/'snapshots/autosave_2240.01.01.sav'
    anchors=(('main',2200,240,'ga25an',node/'seeds'/(STARTS[0]+'.sav'),STARTS[0]),
             ('second',2200,120,ALTERNATE[0],node/'seeds'/(STARTS[1]+'.sav'),STARTS[1]),
             ('later',2220,240,'ga25dr',node/'profiles/ga25dr/monthly/autosave_2220.01.01.sav',save2220['digest']),
             ('last',2240,240,'ga25dr',snap2240,sha256(snap2240.read_bytes()).hexdigest()))
    for name,year,months,tag,path,digest in anchors:
        ids=roster(node,tag)
        s=source((path,digest,f'{year}.01.01'))
        witness=[stream[year*12,j] for j in range(len(ids))] if name=='last' else None
        state=opening(s,ids,witness)
        meta[name]=dict(year=year,months=months,empires=state,source=digest)
        if name=='main':
            continue
        if name=='last':
            for j,cid in enumerate(sorted(ids)):
                row=stream.get((year*12,ids.index(cid)))
                if not row or any(row[k]!=v for k,v in enumerate(state[j]['stock']) if v>=0):
                    raise ValueError('later opening snapshot does not match log')
        labels=collect(logs if name=='second' else [(ids,stream)],year,months,state)
        info[name]=dict(shape=labels.shape,observations=(labels[...,0]>=0).sum((0,1)).tolist(),
                        digest=sha256(labels.tobytes()).hexdigest())
        write(out/(name+'.xz'),pack(labels))
    write(out/'openings.xz',lzma.compress(json.dumps(meta,separators=(',',':')).encode()))
    write(out/'windows.json',json.dumps(info,indent=2).encode())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('node','checks','long','out'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    export(a.node,a.checks,a.long,a.out)
