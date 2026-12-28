"""Check split movement pairs against the species and source/destination group ledgers."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import lzma
from pathlib import Path
import re
from zipfile import ZipFile
import numpy as np
from .expenses55 import block,table,moved
from .series54 import ARMS


def verify(s,cids,inflow,outflow,n,previous=None):
    countries=table(s,b'country')
    colonies=table(s,b'colony')
    groups=table(s,b'pop_groups')
    pair=[]
    for j,amount in ((inflow,n),(outflow,-n)):
        cities=map(int,block(countries[cids[j]],b'controlled_colonies').split())
        matches=[id_ for id_ in cities if moved(colonies[id_])==amount]
        if len(matches)!=1:
            return False
        ids=[]
        for row in groups.values():
            if b'GROWTH_CAT_RESETTLE' not in row:
                continue
            location=re.search(rb'^\t\tplanet=(\d+)$',row,re.M)
            if not location or int(location[1])!=matches[0]:
                continue
            history=block(row,b'last_month_growth_details')
            values=re.findall(rb'GROWTH_CAT_RESETTLE"\s+value=(-?\d+)',history)
            if list(map(int,values))==[amount]:
                ids.append(re.search(rb'\bspecies=(\d+)',block(row,b'key'))[1])
        if not ids and amount<0 and previous is not None:
            # Exhausted source groups can be removed. Require the exact old
            # group size, sole species, matching colony and disappearance.
            prior=table(previous,b'pop_groups')
            census=re.findall(rb'^\t{4}key=(\d+)$',
                              block(colonies[matches[0]],b'last_month_growth_data'),re.M)
            if len(census)!=1:
                return False
            for uid,row in prior.items():
                if uid in groups:
                    continue
                loc=re.search(rb'^\t\tplanet=(\d+)$',row,re.M)
                size=re.search(rb'^\t\tsize=(\d+)$',row,re.M)
                species=re.search(rb'\bspecies=(\d+)',block(row,b'key'))
                if (loc and int(loc[1])==matches[0] and size and int(size[1])==n
                        and species and species[1]==census[0]):
                    ids.append(species[1])
        if len(ids)!=1:
            return False
        pair.append(ids[0])
    return pair[0]==pair[1]


def pairs(node,checks,c):
    result=np.zeros((3,240,11),dtype='u1')
    for a,(name,tag) in enumerate(ARMS):
        rows=json.loads((checks/(name+'-months25.json')).read_bytes())['months']
        for t,r in enumerate(rows[1:]):
            x=c[a,t]
            delta=x[:,24]-x[:,25]
            if delta.sum() or np.count_nonzero(delta)!=2:
                continue
            i,j=delta.argmax(),delta.argmin()
            if x[i,28]!=1 or x[j,28] or x[i,25] or x[j,24]:
                continue
            data=(node/'profiles'/tag/'monthly'/('autosave_'+r['date']+'.sav')).read_bytes()
            if sha256(data).hexdigest()!=r['digest']:
                raise ValueError('save mismatch')
            with ZipFile(BytesIO(data)) as z:
                s=z.read('gamestate')
            ids=sorted(map(int,r['rows']))
            if verify(s,ids,i,j,delta[i]):
                result[a,t,i]=1
            elif t:
                prior=rows[t]
                old=(node/'profiles'/tag/'monthly'/('autosave_'+prior['date']+'.sav')).read_bytes()
                if sha256(old).hexdigest()!=prior['digest']:
                    raise ValueError('prior save mismatch')
                with ZipFile(BytesIO(old)) as z:
                    if verify(s,ids,i,j,delta[i],z.read('gamestate')):
                        result[a,t,i]=1
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for k in ('node','checks','folder'):
        ap.add_argument(k,type=Path)
    a=ap.parse_args()
    x=np.frombuffer(lzma.decompress((a.folder/'charges.xz').read_bytes()),dtype='<i8')
    flags=pairs(a.node,a.checks,x.reshape(33,3,11,241).transpose(1,3,2,0)[:,1:])
    print(int(flags.sum()))
    with (a.folder/'matched.xz').open('xb') as f:
        f.write(lzma.compress(flags.tobytes()))
