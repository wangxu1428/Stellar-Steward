"""Validate matched experimental alloy-shortfall profiles and compare inventories."""
import argparse
import json
from pathlib import Path
from research.deficit29 import Pulse,project
from . import program as p


def inspect(folder,branch):
    meta=json.loads((folder/'probe29.json').read_text())
    if meta['branch']!=branch:
        raise ValueError('Wrong intervention')
    lines=(folder/'logs/game.log').read_text('utf8').splitlines()
    trace={}
    date=None
    prefix='SSTOBS|1|'+folder.name+'|pulse|'
    for line in lines:
        if 'SS29|' in line:
            dt,field,*values=line.split('SS29|')[1].split('|')
            stamp=trace.setdefault(dt,{})
            if field in stamp:
                raise ValueError('Duplicate condition')
            stamp[field]=[float(x) for x in values] or True
        if prefix in line:
            kind,*v=line.split(prefix,1)[1].split('|')
            if kind=='BEGIN':
                date=v[0]
            if kind=='R':
                if not date or v[0] in trace.setdefault(date,{}):
                    raise ValueError('Missing or duplicate accounting pulse')
                trace[date][v[0]]=list(map(float,v[1:]))
            if kind=='END':
                date=None
    rows=[trace[p.date(30*i)] for i in range(1,21)]
    phases=[trace[p.date(30*i+5)] for i in range(2,20)]
    pay=branch in ('net','stock')
    expected={'net':3,'none':3,'stock':15,'liquid':0}[branch]
    if branch!='liquid':
        obs=[Pulse(r['alloys'][0],r['alloys'][2],r['alloys'][3]) for r in rows[2:]]
        path=project('alloys',obs)
        if not path['at_zero'] or path['crossed_first'] or len(path['path'])!=expected:
            raise ValueError('Unexpected exit')
        predicted=[15]+path['path']
    else:
        predicted=[]
    if len([r for r in phases if 'progress' in r])!=len(predicted):
        raise ValueError('Unexpected active duration')
    for i,phase in enumerate(phases):
        if i<len(predicted):
            if phase.get('progress')!=[predicted[i]] or not phase.get('first'):
                raise ValueError('Mismatched stage')
        enabled=pay and i<len(predicted)
        if bool(phase.get('invest'))!=enabled or phase['stock'][1:]!=([.5,.5] if enabled else [0.,0.]):
            raise ValueError('Unconfirmed approach')
    return meta,rows,predicted


def review(profiles):
    data={}
    identity=set()
    for name,path in profiles.items():
        meta,rows,progress=inspect(path,name)
        identity.add((meta['source'],meta['build']))
        data[name]=dict(progress=progress,stock={k:v[0] for k,v in rows[-1].items()},
                        april={k:v[1] for k,v in rows[2].items()})
    if len(identity)!=1:
        raise ValueError('Different input or executable')
    for name,ref in [('net','none'),('stock','liquid')]:
        for field in ('stock','april'):
            values=data[name][field]
            data[name][field+'_difference']={k:round(x-data[ref][field][k],5) for k,x in values.items()}
    return data


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    for name in ('net','stock','none','liquid'):
        cli.add_argument(name,type=Path)
    print(json.dumps(review(vars(cli.parse_args())),allow_nan=False))
