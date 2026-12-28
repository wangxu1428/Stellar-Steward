"""Budget stress on observed stock paths. Does not simulate combat or issue orders.

Each scenario is an incremental monthly demand for alloys, energy and consumer
goods on top of normal activity. Repeat a contiguous historical year twice,
preserving joint movements, including discretionary spending. Do not count
a resource paid twice. Normal budgets alone form a separate sensitivity case.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from . import panel17, runner

KEYS=('alloys','energy','consumer_goods')
CASES={'light':(5.,5.,0.),'medium':(10.,10.,0.),'heavy':(20.,20.,0.)}
HORIZON=24


def runway(stock,changes,demand):
    """Return completed months and first short resources. Equality is affordable."""
    if not changes or len(stock)!=3 or len(demand)!=3 or any(len(v)!=3 for v in changes):
        raise ValueError('Missing monthly joint history')
    if not all(math.isfinite(x) for a in (stock,demand,*changes) for x in a) or min(demand)<0:
        raise ValueError('Non-finite or negative demand')
    balance=list(stock)
    for i in range(HORIZON):
        for j,delta in enumerate(changes[i%len(changes)]):
            balance[j]+=delta-demand[j]
        missing=[k for k,x in zip(KEYS,balance) if x < -1e-5]
        if missing:
            return i,missing
    return HORIZON,[]


def paths(frames):
    """Return the 12-month changes for each non-overlapping previous year."""
    if len(frames)<13 or (len(frames)-1)%12:
        raise ValueError('Need complete years')
    out=[]
    for i in range(0,len(frames)-1,12):
        out.append([tuple(b['resources'][k]['stock']-a['resources'][k]['stock'] for k in KEYS)
                    for a,b in zip(frames[i:i+12],frames[i+1:i+13],strict=True)])
    return out


def stress(frames,demand):
    current=frames[-1]['resources']
    stock=tuple(current[k]['stock'] for k in KEYS)
    net=tuple(current[k]['net'] for k in KEYS)
    draws=[runway(stock,p,demand) for p in paths(frames)]
    months=sorted(m for m,_ in draws)
    cash=Counter(k for _,keys in draws for k in keys)
    return dict(worst=months[0],lower_median=months[(len(months)-1)//2],
                full=sum(m==HORIZON for m in months),years=len(months),
                first_short=dict(cash),net_only=runway(stock,[net],demand)[0])


def evaluate(frames):
    if len(frames)!=121:
        raise ValueError('Requires ten years')
    # Walk forward at each anniversary from year 3 to 8. Compare the
    # forecast with replay of the following 24 observed months plus the
    # same hypothetical drain. No wartime behavioural response is observed.
    out={}
    for name,demand in CASES.items():
        tests=[]
        for t in range(36,97,12):
            past=stress(frames[:t+1],demand)
            stock=tuple(frames[t]['resources'][k]['stock'] for k in KEYS)
            first,second=paths(frames[t:t+25])
            realized,_=runway(stock,first+second,demand)
            tests.append(dict(month=t,conditional=realized,median=past['lower_median'],
                              net=past['net_only'],worst=past['worst']))
        out[name]=dict(end=stress(frames,demand),checks=tests)
    return out


def analyze(profile):
    plan=json.loads(runner.local(profile/'plan.json').read_bytes())
    result=json.loads(runner.local(profile/'result.json').read_bytes())
    log=runner.local(profile/'logs/game.log')
    if (plan['template']!='decade' or result['log_hash']!=runner.digest(log) or
            result['script_alerts'] or result['observed']!=121):
        raise ValueError('Need a complete ten-year profile')
    data=panel17.read(log.read_text('utf8',errors='replace'),plan)
    countries=[dict(unit=f'C{i+1:02d}',cases=evaluate(frames)) for i,(_,frames) in
               enumerate(sorted(data.values(),key=lambda pair:pair[0]['country_id']))]
    metrics={}
    for name in CASES:
        rows=[r['cases'][name] for r in countries]
        checks=[test for row in rows for test in row['checks']]
        metrics[name]=dict(checks=len(checks),end_median_full=sum(r['end']['lower_median']==24 for r in rows),
            mean_absolute_months={k:round(sum(abs(t[k]-t['conditional']) for t in checks)/len(checks),4)
                                  for k in ('net','median','worst')},
            false_safe={k:sum(t[k]==24 and t['conditional']<24 for t in checks) for k in ('net','median','worst')})
    return dict(tag=plan['run_id'],type='fixed_activity_counterfactual',keys=KEYS,cases=CASES,
                horizon=HORIZON,metrics=metrics,countries=countries)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('profile',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    runner.write(args.output,analyze(args.profile))
