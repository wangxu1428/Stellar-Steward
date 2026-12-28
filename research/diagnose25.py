"""Attribute every rejected construction to the first binding decision gate."""
from collections import Counter
import json
import numpy as np
from lab import panel17
from . import actual24, linked22, replay22


def explain(profile,archive):
    plan=json.loads((profile/'plan.json').read_bytes())
    log=(profile/'logs/game.log').read_text('utf8',errors='replace')
    data=json.loads(archive.read_bytes())
    if data['run']!=plan['run_id'] or len(data['months'])!=plan['params']['months']+1:
        raise ValueError('Wrong archive')
    from lab.invest25 import readings
    modes,_=actual24.activity(readings(log,plan),plan['params']['months'])
    panel=panel17.read(log,plan)
    initial={}
    p=linked22.Planner()
    results=Counter()
    for i,m in enumerate(data['months'][:-1]):
        group=[]
        for key,(who,frames) in panel.items():
            cid=who['country_id']
            row=m['rows'][str(cid)]
            if not i:
                initial[cid]=actual24.ready(row['fleet'])
            mode=modes.get((key,m['date']),'unobserved')
            x,_=actual24.inputs(row,frames[i],mode,initial[cid])
            group.append((cid,x))
            planets=row['jobs']['planets'] or []
            results.update(dict(rows=1,source=int(x['jobs'][0]>0),
                local=int(any(x['jobs'][1:])),cross_upper=int(any(
                    a['planet_id']!=b['planet_id'] and actual24.supply(a)>0 and any(b['jobs'][1:])
                    for a in planets for b in planets if None not in (a['planet_id'],b['planet_id'])))))
        state=p.full(replay22.pack(group)[1])
        runway=state['runway']
        wealth=(runway[:,:,1:6]*state['sell'][:,None,:]).sum(2)+runway[:,:,6]*1000
        active=state['construction'] & (state['reinforce'][:,:,0]==1)
        sites=p.plans[:,1]>0
        before=np.ones(len(group),bool)
        for gate,metric in [('site_or_crew',None),('runway',runway[:,:,0]),
                            ('hulls',p.plans[None,:,2]),('wealth',wealth)]:
            if metric is not None:
                active &= metric==np.where(active,metric,-2**62).max(1,keepdims=True)
            now=(active & sites).any(1)
            results[gate]+=int((before & ~now).sum())
            before=now
        if not np.array_equal(active.argmax(1),state['choice']):
            raise AssertionError('Diagnostic drift')
        wins=sites[state['choice']]
        results['tie_lost']+=int((before & ~wins).sum())
        results['selected']+=int(wins.sum())
    return results
