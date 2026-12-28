"""Disentangle repeated-control noise from country-modifier timing."""
from decimal import Decimal
from pathlib import Path
import argparse
import json
from .check42 import delta,load,require
from research.timing42 import phase_trace


def split(record):
    readings={}
    for d,k,*v in record['rows']:
        if k in ('residents','workers'):
            require((d,k) not in readings,'duplicate growth measurement')
            require(len(v)==(4 if k=='residents' else 6),'incomplete job vector')
            values=tuple(map(Decimal,v))
            require(all(x.is_finite() for x in values),'invalid sample')
            readings[d,k]=values
    require(set(readings)=={(d,k) for d in range(30,301,30) for k in ('residents','workers')},
            'incomplete growth series')
    return dict(record,rows=[r for r in record['rows'] if r[1] not in ('residents','workers')]),readings


def contrast(left,right):
    a,xa=split(left)
    b,xb=split(right)
    rows=delta(a,b)
    reference=phase_trace()
    require(len(rows)==len(reference),'missing observations')
    flags=[]
    amounts=[]
    for z in (left,right):
        case=z['meta']['case']
        require(case in ('growth','growth_control','growth_placebo'),'unknown case')
        flags.append(int(case!='growth_control'))
        amounts.append(int(case=='growth'))
    changes=[]
    errors=[]
    for row,ref,l,r in zip(rows,reference,a['rows'],b['rows'],strict=True):
        d,k,*v=row
        require((d,k)==ref[:2] and len(row)==len(ref),'unexpected timestamp or measurement')
        if k.endswith(('_edge','_other')):
            require([int(l[2]),int(r[2])]==[ref[2]*f for f in flags],'modifier presence changed')
            continue
        target=[q*(amounts[0]-amounts[1]) for q in ref[2:]]
        require(v[0]==target[0],'export disagrees with expected modifier')
        if v!=target:
            errors.append((d,k,v[1]-target[1],v[2]-target[2]))
        if k=='monthly':
            def diff(name):
                return [x-y for x,y in zip(xa[d,name],xb[d,name],strict=True)]
            changes.append(dict(day=d,residents=diff('residents'),workers=diff('workers'),
                                income_error=v[1]-target[1],stock_error=v[2]-target[2]))
    ds=[c['day'] for c in changes if any(c['residents']+c['workers'])]
    return dict(traces=[left['log'],right['log']],checks=len(rows),rows_different=len(errors),
                first_error=errors[0] if errors else None,first_covariate=ds[0] if ds else None,
                exact=not errors and not ds,months=changes)


def audit(node,treated,control,placebo):
    a=[load(node,t,'growth') for t in treated]
    b=[load(node,t,'growth_control') for t in control]
    z=load(node,placebo,'growth_placebo')
    labels=treated+control+[placebo]
    require(len(set(labels))==len(labels),'same profile counted twice')
    pairs=[]
    for name,group in [('treated',a),('control',b)]:
        for i,s in enumerate(group):
            pairs.append((name+str(i)+' vs zero',contrast(s,z)))
            if i:
                pairs.append((name+str(i)+' vs repeat',contrast(s,group[0])))
    for i,(x,y) in enumerate(zip(a,b,strict=True)):
        pairs.append((f'treated vs control {i}',contrast(x,y)))
    return dict(profiles=labels,build=z['meta']['build'],seed=z['meta']['seed'],
                manifest=z['meta']['manifest'],pairs=dict(pairs))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('node',type=Path)
    p.add_argument('--treated',required=True,nargs='+')
    p.add_argument('--control',required=True,nargs='+')
    p.add_argument('--placebo',required=True)
    v=audit(**vars(p.parse_args()))
    print(json.dumps(v,indent=2,default=str))
    if not all(r['exact'] for r in v['pairs'].values()):
        raise SystemExit(1)
