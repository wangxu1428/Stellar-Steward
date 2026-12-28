"""Collect cumulative market counters and simultaneous lab price samples, not estimates."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
import re
import lzma
import json
import numpy as np
from .series54 import ARMS
from .export53 import fixed

ITEMS=('energy','minerals','food','consumer_goods','alloys')
INDEX=(0,1,2,9,10)


def counters(arg):
    path,digest,cids,initial=arg
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=digest:
        raise ValueError('wrong save')
    with ZipFile(BytesIO(raw)) as z:
        block=z.read('gamestate').split(b'\nmarket=\n{',1)[1].split(b'\n}',1)[0].decode()
    match=re.search(r'\bid=\s*\{([^}]*)\}',block)
    if match is None:
        if initial and 'resources_bought' not in block and 'resources_sold' not in block:
            return [[[0]*len(INDEX) for _ in cids] for _ in range(2)]
        raise ValueError('no market id table')
    ids=list(map(int,match[1].split()))
    if len(set(ids))!=len(ids) or not set(cids)<=set(ids):
        raise ValueError('ambiguous market index')
    result=[]
    for name in ('resources_bought','resources_sold'):
        rows={}
        if '\n\t'+name+'=' in block:
            text=block.split('\n\t'+name+'=',1)[1].split('\n\t}',1)[0]
            pairs=re.findall(r'country=(\d+)\s+amount=\s*\{([^}]*)\}',text)
            if len(pairs)!=text.count('country='):
                raise ValueError('partial market counters')
            for key,amount in pairs:
                cid=ids[int(key)]
                if cid in rows:
                    raise ValueError('duplicate country in counters')
                values=amount.split()
                rows[cid]=[fixed(values[i]) for i in INDEX]
        result.append([rows.get(cid,[0]*len(INDEX)) for cid in cids])
    return result


def stamps(tag,text):
    quotes={}
    key=None
    token='|1|'+tag+'_c'
    for line in text.splitlines():
        if token not in line or ('SSTROW' not in line and 'SSTALT' not in line):
            continue
        seat,_,kind,*row=line.split(token,1)[1].strip().split('|')
        if kind=='BEGIN':
            key=(int(seat),row[0])
        elif kind=='P' and row[0] in ITEMS:
            if key is None or key[0]!=int(seat):
                raise ValueError('unbound quote')
            k=(*key,row[0])
            v=tuple(fixed(x) if x!='NA' else -1 for x in row[1:3])
            if quotes.setdefault(k,v)!=v:
                raise ValueError('divergent quotes')
    return quotes


def read(node,checks):
    result=[]
    for artifact,tag in ARMS:
        data=json.loads((checks/(artifact+'-months25.json')).read_bytes())
        home=node/'profiles'/tag
        order=[x['country_id'] for x in json.loads((home/'plan.json').read_bytes())['panel']]
        entries=data['months']
        cids=sorted(order)
        if data['run']!=tag or len(entries)!=241 or any(sorted(map(int,t['rows']))!=cids for t in entries):
            raise ValueError('market panel mismatch')
        prices=stamps(tag,(home/'logs/game.log').read_text(encoding='utf8'))
        items=[]
        for i,t in enumerate(entries):
            p=(home/'monthly'/('autosave_'+t['date']+'.sav') if i else
               node/'seeds'/(t['digest']+'.sav'))
            items.append((p,t['digest'],cids,i==0))
        arm=[]
        with ThreadPoolExecutor(max_workers=3) as workers:
            for t,(buy,sell) in zip(entries,workers.map(counters,items),strict=True):
                frame=[]
                for j,cid in enumerate(cids):
                    q=[prices.get((order.index(cid),t['date'],k),(-1,-1)) for k in ITEMS]
                    frame.append(buy[j]+sell[j]+[v[0] for v in q]+[v[1] for v in q])
                arm.append(frame)
        result.append(arm)
        print(tag,'exported',len(arm),flush=True)
    return np.array(result,dtype='<i8')


def pack(x):
    return lzma.compress(x.transpose(3,0,2,1).copy().tobytes(),preset=5)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('node','checks','out'):
        p.add_argument(key,type=Path)
    args=p.parse_args()
    x=read(args.node,args.checks)
    a=pack(x[:,:,:,:10])
    b=pack(x[:,:,:,10:])
    for prefix,blob in [('volume',a),('price',b)]:
        with (args.out/(prefix+'.xz')).open('xb') as f:
            f.write(blob)
        print(prefix,len(blob),sha256(blob).hexdigest())
