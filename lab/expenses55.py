"""Read-only auxiliary evidence from lab saves. No player files or names in exports."""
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
from .series54 import ARMS, BASKET
from .export53 import fixed
from .queues24 import _table

EXEMPT={'civic_corvee_system','civic_machine_ota_updates','civic_hive_subsumed_will'}


def table(s,key):
    part=s.split(b'\n'+key+b'=\n{',1)[1].split(b'\n}\n',1)[0]
    return {int(k):v for k,v in re.findall(rb'\n\t(\d+)=\n\t\{\n(.*?)\n\t\}',part,re.S)}


def block(s,k):
    m=re.search(rb'(?m)^(\t+)'+k+rb'=\n\1\{\n(.*?)^\1\}',s,re.S)
    return m[2] if m else b''


def amount(s):
    return {k.decode():fixed(v.decode()) for k,v in re.findall(rb'(\w+)=(-?[\d.]+)',s)}


def moved(colony):
    z=block(colony,b'last_month_growth_data')
    return sum(map(int,re.findall(rb'key="GROWTH_CAT_RESETTLE"\s+value=(-?\d+)',z)))


def extract(entry):
    path,digest,cids=entry
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=digest:
        raise ValueError('save changed')
    with ZipFile(BytesIO(raw)) as f:
        s=f.read('gamestate')
    countries=table(s,b'country')
    colonies=table(s,b'colony')
    fleets=table(s,b'fleet')
    members={}
    for cid in cids:
        c=countries[cid]
        civics=set(re.findall(r'"(\w+)"',block(c,b'civics').decode()))
        leaders=set(map(int,block(c,b'owned_leaders').split()))
        traditions=set(re.findall(rb'"(\w+)"',block(c,b'traditions')))
        size=re.search(rb'\n\t\tempire_size=(\d+)',c)
        transfers=[moved(colonies[int(k)]) for k in block(c,b'controlled_colonies').split()]
        stations={}
        for fid in map(int,re.findall(rb'\bfleet=(\d+)',block(c,b'owned_fleets'))):
            fleet=fleets[fid]
            for match in re.finditer(rb'(?m)^(\t+)build_orbital_station_order=\n\1\{\n(.*?)^\1\}',fleet,re.S):
                order=match[2]
                uid=int(re.search(rb'\border_id=(\d+)',order)[1])
                target=int(re.search(rb'\bid=(\d+)',block(order,b'deposit_holder'))[1])
                kind=re.search(rb'\bclass=(\w+)',order)[1]
                key=(cid,fid,uid,target,kind)
                prices=amount(block(order,b'resources'))
                if stations.setdefault(key,prices)!=prices:
                    raise ValueError('conflicting orbital prices')
        members[cid]=(stations,leaders,traditions,
                      [sum(max(0,n) for n in transfers),sum(max(0,-n) for n in transfers),
                       int(bool(EXEMPT&civics)),int(size[1]) if size else -1])
    body=s.split(b'\nconstruction=\n{\n')[1].split(b'\n}\n',1)[0].decode()+'\n'
    projects={}
    for uid,row in _table(body,'items'):
        payer=re.search(r'^\t{4}paying_country=(\d+)$',row,re.M)
        if not payer or int(payer[1]) not in members:
            continue
        cid=int(payer[1])
        f=dict(re.findall(r'^\t{4}(\w+)=([^\n]*)$',row,re.M))
        kind=next(k for k in f if k.startswith('buildable_'))
        key=(cid,uid,f['queue'],kind)
        projects[key]=(amount(block(row.encode(),b'resources')),fixed(f.get('progress','0')),
                       fixed(f.get('progress_needed','0')))
    return members,projects


def panel(node,checks,artifact,tag):
    home=node/'profiles'/tag
    data=json.loads((checks/(artifact+'-months25.json')).read_bytes())
    roster=json.loads((home/'plan.json').read_bytes())['panel']
    cids=sorted(x['country_id'] for x in roster)
    player={x['country_id'] for x in roster if x['player']}
    dates=data['months']
    jobs=[]
    if len(dates)!=241 or data['run']!=tag:
        raise ValueError('panel')
    for i,t in enumerate(dates):
        if t['date']!=f'{2200+i//12}.{1+i%12:02}.01' or sorted(map(int,t['rows']))!=cids:
            raise ValueError('alignment')
        jobs.append((home/'monthly'/('autosave_'+t['date']+'.sav') if i else
                     node/'seeds'/(t['digest']+'.sav'),t['digest'],cids))
    moves=Counter()
    for seat,y,m in re.findall(rb'SSTTRACE\|'+tag.encode()+rb'_c(\d+)\|(\d+)\.(\d+)\.\d+\|move\|',
                               (home/'logs/game.log').read_bytes()):
        moves[roster[int(seat)]['country_id'],(int(y)-2200)*12+int(m)]+=1
    output=[]
    seen=set()
    orders=set()
    last={}
    previous={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i,(rows,projects) in enumerate(pool.map(extract,jobs)):
            fees={cid:Counter() for cid in cids}
            exits={cid:Counter() for cid in cids}
            for key,(price,_,_) in projects.items():
                if key not in seen and i:
                    fees[key[0]].update(price)
            for key in last.keys()-projects.keys():
                price,progress,needed=last[key]
                # A vanished unstarted or far-from-finished item is only a refund candidate.
                if needed>0 and 2*progress<needed:
                    exits[key[0]].update(price)
            frame=[]
            for cid in cids:
                ships,leaders,traditions,aux=rows[cid]
                orbital=Counter()
                for key in ships.keys()-orders:
                    if i:
                        orbital.update(ships[key])
                orders.update(ships)
                old=previous.get(cid,rows[cid])
                frame.append([*[fees[cid][k] for k in BASKET],*[orbital[k] for k in BASKET],
                              *[exits[cid][k] for k in BASKET],*aux,moves[cid,i],int(cid in player),
                              len(traditions-old[2]),len(old[2]),len(leaders-old[1])])
            output.append(frame)
            seen.update(projects)
            previous,last=rows,projects
    return output


def main():
    parser=argparse.ArgumentParser()
    for arg in ('node','checks','out'):
        parser.add_argument(arg,type=Path)
    a=parser.parse_args()
    rows=[]
    for arm in ARMS:
        rows.append(panel(a.node,a.checks,*arm))
        print(arm[1],len(rows[-1]),flush=True)
    x=np.asarray(rows,dtype='<i8').transpose(3,0,2,1).copy()
    with a.out.open('xb') as f:
        f.write(lzma.compress(x.tobytes(),preset=5))
    print(x.shape,a.out.stat().st_size,sha256(a.out.read_bytes()).hexdigest())


if __name__=='__main__':
    main()
