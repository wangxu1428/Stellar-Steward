"""Check complete, recorded native probe traces without launching a game."""
from decimal import Decimal
from pathlib import Path
import argparse
import json
from .experiments42 import read
from . import runner
from research.replay42 import scope_predictions


def require(test,message):
    if not test:
        raise ValueError(message)


def load(node,tag,case):
    if not tag.isalnum() or not tag.startswith('env4'):
        raise ValueError('invalid lab tag')
    x=read(node/'profiles'/tag)
    require(not x['errors'],str(x['errors'][:3]))
    meta=x['meta']
    require(meta['case']==case,'different experiment')
    require(runner.digest(node/'seeds'/(meta['seed']+'.sav'))==meta['seed'],'seed changed')
    return x


def identity(x):
    return tuple(x['meta'][k] for k in ('build','manifest','seed'))


def check_scope(rows):
    goal=scope_predictions()
    actual={(d,k):int(v) for d,k,v in rows}
    require(len(rows)==len(actual),'repeated observation')
    require(actual==goal,'different scope responses '+str(sorted(goal.items()^actual.items())[:5]))
    return dict(rows=len(rows),predictions=len(goal))


def delta(x,y):
    require(identity(x)==identity(y),'not a matched pair')
    paired=[]
    for left,right in zip(x['rows'],y['rows'],strict=True):
        require(left[:2]==right[:2],f'diverged event order {left[:2]} {right[:2]}')
        values=[Decimal(a)-Decimal(b) for a,b in zip(left[2:],right[2:],strict=True)]
        require(all(v.is_finite() for v in values),'invalid samples')
        paired.append((*left[:2],*values))
    return paired


def check_timing(case,x,y):
    from research.timing42 import phase_trace,clock_trace
    if case=='clock':
        expected=clock_trace()
        for sample in (x,y):
            for d,k,*values in sample['rows']:
                if k.endswith('_flag'):
                    truth=3<d<6 or (d==3 and k!='before_flag')
                    require(values==[str(int(truth))],'timed flag changed')
                if k in ('call_begin','call_end'):
                    require(values==['1'],'call marker changed')
    elif case=='phase':
        expected=phase_trace()
    else:
        raise ValueError('unknown clock')
    obs=delta(x,y)
    require(len(obs)==len(expected),'wrong number of samples')
    off=[]
    ledger=[]
    for row,goal in zip(obs,expected):
        require(len(row)==len(goal) and row[:2]==goal[:2],'unexpected measurement order')
        require(row[2]==goal[2],f'wrong time or magnitude {row} versus {goal}')
        if len(row)==5:
            if row!=goal:
                off.append((row[0],row[1],row[3]-goal[3],row[4]-goal[4]))
            if row[1]=='monthly':
                ledger.append((row[0],row[2],row[3],row[4]))
    return dict(rows=len(obs),timing_equal=len(obs),ledger_unequal=len(off),
                first_difference=off[0] if off else None,months=ledger,
                max_stock_error=max((abs(t[3]) for t in off),default=0),
                exact=not off)


def verify(node,case,tags):
    seen=set()
    device=None
    results=[]
    for item in tags:
        names=item.split(',')
        x=load(node,names[0],case)
        build,manifest,seed=identity(x)
        if device is None:
            device=(build,manifest)
        require((build,manifest)==device,'mixed game builds')
        require(seed not in seen,'same opening counted twice')
        seen.add(seed)
        traces=[x]
        if case=='scope':
            require(len(names)==1,'one scope tag per opening')
            stats=check_scope(x['rows'])
        elif case in ('clock','phase'):
            require(len(names)==2,'treated and control required')
            control=load(node,names[1],case+'_control')
            traces.append(control)
            stats=check_timing(case,x,control)
        else:
            raise ValueError('unregistered validator')
        results.append(dict(seed=seed,profiles=names,logs=[t['log'] for t in traces],
                            background=[t['other_errors'] for t in traces],**stats))
    require(len(results)>0,'no runs')
    return dict(case=case,build=device[0],manifest=device[1],results=results)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('node',type=Path)
    p.add_argument('case')
    p.add_argument('tags',nargs='+')
    report=verify(**vars(p.parse_args()))
    print(json.dumps(report,indent=2,default=str))
    if any(not r.get('exact',True) for r in report['results']):
        raise SystemExit(1)
