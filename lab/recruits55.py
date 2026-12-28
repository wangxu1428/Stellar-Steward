"""Recover newly recruited leaders and their observable base levels."""
import argparse
from io import BytesIO
import json
import lzma
import re
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
import numpy as np
from .expenses55 import table,block
from .series54 import ARMS


def read(node,checks,charges):
    out=np.zeros((3,240,11,2),dtype='<i8')
    for a,(name,tag) in enumerate(ARMS):
        months=json.loads((checks/(name+'-months25.json')).read_bytes())['months']
        def frame(i):
            t=months[i]
            path=(node/'profiles'/tag/'monthly'/('autosave_'+t['date']+'.sav') if i else
                  node/'seeds'/(t['digest']+'.sav'))
            raw=path.read_bytes()
            if sha256(raw).hexdigest()!=t['digest']:
                raise ValueError('wrong save')
            with ZipFile(BytesIO(raw)) as z:
                s=z.read('gamestate')
            return table(s,b'country'),table(s,b'leaders')
        for t in np.flatnonzero(charges[a,1:].any(-1)):
            before,_=frame(t)
            after,leaders=frame(t+1)
            for j,cid in enumerate(sorted(map(int,months[t]['rows']))):
                old=set(block(before[cid],b'owned_leaders').split())
                new=set(block(after[cid],b'owned_leaders').split())-old
                if len(new)!=charges[a,t+1,j]:
                    raise ValueError('leader count')
                for uid in new:
                    row=leaders[int(uid)]
                    kind=re.search(rb'^\t\tclass="(\w+)"',row,re.M)[1]
                    stamp=re.search(rb'^\t\trecruitment_date=\s*"([\d.]+)"',row,re.M)[1].decode()
                    if kind not in (b'commander',b'scientist',b'official'):
                        continue
                    if months[t]['date']<=stamp<months[t+1]['date']:
                        level=int(re.search(rb'^\t\tlevel=(\d+)',row,re.M)[1])
                        bonus=int(re.search(rb'^\t\tbonus_skill_level=(-?\d+)',row,re.M)[1])
                        x=max(0,level-bonus-1)
                        out[a,t,j]+=(1,100+50*x*x+25*x)
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for k in ('node','checks','folder'):
        parser.add_argument(k,type=Path)
    args=parser.parse_args()
    x=np.frombuffer(lzma.decompress((args.folder/'charges.xz').read_bytes()),dtype='<i8')
    data=read(args.node,args.checks,x.reshape(33,3,11,241)[32].transpose(0,2,1))
    with (args.folder/'recruits.xz').open('xb') as f:
        f.write(lzma.compress(data.tobytes()))
    print(data.sum((0,1,2)))
