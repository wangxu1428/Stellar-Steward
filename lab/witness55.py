"""Month opening to resettlement-hook balance differences, with no closing stock."""
from pathlib import Path
import argparse
import json
import lzma
import re
import numpy as np
from .series54 import ARMS
from .export53 import fixed


def read(node,checks):
    out=np.zeros((3,240,11,3),dtype='<i8')
    for a,(artifact,tag) in enumerate(ARMS):
        home=node/'profiles'/tag
        roster=[str(x['country_id']) for x in json.loads((home/'plan.json').read_bytes())['panel']]
        who=sorted(roster,key=int)
        rows=json.loads((checks/(artifact+'-months25.json')).read_bytes())['months']
        trace=rb'SSTTRACE\|'+tag.encode()+rb'_c(\d+)\|(\d+)\.(\d+)\.(\d+)\|move\|([^|]+)\|([^|]+)\|'
        for seat,y,m,d,energy,unity in re.findall(trace,(home/'logs/game.log').read_bytes()):
            i=(int(y)-2200)*12+int(m)-1
            if not 0<=i<240 or int(d)==1:
                continue
            cid=roster[int(seat)]
            stock=rows[i]['rows'][cid]['stock']
            r=out[a,i,who.index(cid)]
            if r[0]:
                raise ValueError('ambiguous move')
            r[:]=int(d),fixed(stock['energy'])-fixed(energy.decode()),fixed(stock['unity'])-fixed(unity.decode())
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('node','checks','out'):
        p.add_argument(key,type=Path)
    args=p.parse_args()
    x=read(args.node,args.checks)
    with args.out.open('xb') as f:
        f.write(lzma.compress(x.tobytes()))
    print(args.out.stat().st_size)
