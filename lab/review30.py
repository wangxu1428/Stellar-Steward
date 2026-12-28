"""Pair native scope observations. No quote or injected stock counts as an execution."""
import argparse
from pathlib import Path
import json
from .deficit30 import CASES,SPECIAL,cases
from . import program
from research.rules30 import compile_rules,static_shortages,typical


def read(profile):
    meta=json.loads((profile/'probe29.json').read_text())
    lines=(profile/'logs/game.log').read_text('utf8').splitlines()
    series={}
    quotes={}
    for line in lines:
        if 'D30|' in line:
            r,dt,k,v=line.split('D30|')[1].strip().split('|')
            key=(r,dt,k)
            if key in series:
                raise ValueError('Duplicate lab evidence')
            series[key]=float(v)
        prefix='SSTOBS|1|'+profile.name+'|pulse|P|'
        if prefix in line:
            r,b,s=line.split(prefix)[1].split('|')
            if b!='NA' and s!='NA':
                quotes.setdefault(r,[]).append((float(b),float(s)))
    rows={}
    for i,(r,_,_,_) in enumerate(cases(meta['branch'])):
        def values(k):
            return [series.get((r,program.date(i*300+t),k)) for t in (2,32,36,62,65,95,125,155,185,215,275)]
        values0=values('effect')
        if None in values0:
            raise ValueError('Missing intervention receipt')
        rows[r]=dict(modifier=values0,progress=values('progress'),
            selected=values('selected').count(1.),deficit=values('deficit').count(1.))
    return meta,rows,{r:dict(n=len(x),first=x[0],last=x[-1]) for r,x in quotes.items()}


def verify(game,profiles):
    rules=compile_rules(game,typical())
    special=static_shortages(game)
    records=[read(p) for p in profiles]
    if len(set((m['build'],m['source']) for m,_,_ in records))!=1:
        raise ValueError('Unmatched campaigns')
    if [m['branch'] for m,_,_ in records]!=['invest','control','upkeep','upkeep_control']:
        raise ValueError('Unexpected intervention order')
    result={}
    for i,(r,_,option,measure) in enumerate(CASES+SPECIAL):
        a,b=records[:2] if i<5 else records[2:]
        x,y=a[1][r],b[1][r]
        if option:
            expected=rules[r]['options'][option][measure]
            path=[None,None,None,15,15,10,5,0,None,None,None]
            if x['progress']!=path or y['progress']!=path or x['selected']!=4 or y['selected']:
                raise ValueError('Progress or selection mismatch '+r)
            changes=[round(u-v,5) for u,v in zip(x['modifier'],y['modifier'])]
            if changes!=[0.]*4+[expected]*4+[0.]*3:
                raise ValueError('Modifier mismatch '+r)
            result[r]=dict(approach=option,measure=measure,delta=expected,samples=4,progress=[15,10,5,0])
        else:
            change=[round(z-x['modifier'][0],5) for z in x['modifier']]
            result[r]=dict(measure=measure,configured=special[r][measure],
                observed=change,matched=special[r][measure] in change,deficit_samples=x['deficit'])
    return dict(resources=result,quotes=records[2][2],negative_output_only={
        r:sum(n is not None for n in records[0][1][r]['progress']) for r,_,_,_ in CASES[5:]})


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('game',type=Path)
    cli.add_argument('profiles',nargs=4,type=Path)
    a=cli.parse_args()
    print(json.dumps(verify(a.game,a.profiles),allow_nan=False))
