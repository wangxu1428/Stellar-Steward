"""Withheld histories. Compare the pulse to each original save before scoring."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import lzma
from pathlib import Path
import numpy as np
from .windows56 import roster,plan,read_log,collect,STARTS,write
from .industry56 import ledger,BASKET,scalar,pack,block,table,amount,source

EXTRA=('ga25dr','ga25dg','ga25er')


def read(args):
    path,digest,date,ids=args
    actual=sha256(path.read_bytes()).hexdigest()
    if digest is not None and actual!=digest:
        raise ValueError('record changed')
    cc=table(source((path,actual,date)),b'country')
    rows=[]
    for cid in ids:
        c=cc[cid]
        stock=amount(block(block(c,b'standard_economy_module'),b'resources'))
        _,net,mask=ledger(c)
        cols=[stock.get(k,0 if k in mask else -1) for k in BASKET]
        rows.append([*cols,*net[:8],scalar(c,b'empire_size'),len(block(c,b'owned_planets').split())])
    return actual,rows


def export(node,checks,out):
    meta=json.loads(lzma.decompress((out/'openings.xz').read_bytes()))['main']
    original=roster(node,'ga25an')
    result=[]
    info={}
    for tag in EXTRA:
        home=node/'profiles'/tag
        ids=roster(node,tag)
        if sorted(ids)!=sorted(original) or plan(node,tag)['params']['baseline']!=STARTS[0]:
            raise ValueError('different initial condition')
        log=home/'logs/game.log'
        data,repairs=read_log(log,tag)
        pulses=collect([(ids,data)],2200,240,meta['empires'])[0]
        archive=checks/(tag+'-months25.json')
        links=json.loads(archive.read_bytes())['months'] if archive.exists() else None
        tasks=[]
        for i in range(1,241):
            date=f'{2200+i//12}.{i%12+1:02d}.01'
            digest=links[i]['digest'] if links else None
            tasks.append((home/'monthly'/('autosave_'+date+'.sav'),digest,date,sorted(ids)))
        with ThreadPoolExecutor(max_workers=3) as pool:
            hashes,rows=zip(*pool.map(read,tasks))
        actual=np.asarray(rows,dtype='<i8')
        if np.any((actual[...,:8]<0)!=(pulses[...,:8]<0)):
            raise ValueError('check sparse stock')
        differences=[[int(t)+1,int(j),int(k),int(pulses[t,j,k]),int(actual[t,j,k])]
                     for t,j,k in np.argwhere(actual!=pulses)]
        info[tag]=dict(repairs=repairs,log=sha256(log.read_bytes()).hexdigest(),
                       saves=sha256(''.join(hashes).encode()).hexdigest(),
                       differences=differences,attested=bool(links))
        print(tag,len(differences),len(repairs),flush=True)
        result.append(actual)
    labels=np.stack(result)
    info['external']=dict(arms=EXTRA,shape=labels.shape,digest=sha256(labels.tobytes()).hexdigest())
    write(out/'external.xz',pack(labels))
    write(out/'controls.json',json.dumps(info,indent=2).encode())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('node','checks','out'):
        p.add_argument(arg,type=Path)
    a=p.parse_args()
    export(a.node,a.checks,a.out)
