"""Validate a completed panel and export a privacy-minimized forecast comparison.

python -B -m lab.residual18 <profile> <new-directory>
Use --retrospective explicitly for panels recorded before the trend rule.
First-year and later intervals are separated by the *opening* of the month.
Late records stay in the totals and are also scored in a separate cohort.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

from . import audit, drift17, forecast18, observer, panel17, reconcile, runner

MODELS=('opening','drift17','trend18')
ABS_TOL=0.05
REL_TOL=0.001


def _check(test,message):
    if not test:
        raise ValueError(message)


def _decode(text):
    return json.loads(text,object_pairs_hook=reconcile._unique)


def _score(actual,estimate):
    return reconcile._errors(actual,estimate,ABS_TOL,REL_TOL)


def _sample(values,resource,actual):
    # A single resource and up to four openings suffice to recompute both
    # corrections. No country name, ID, date, save, log or origin is exported.
    return dict(resource=resource,actual=actual,
                history=[[r['net'],r['revenue'],r['expenses']] for r in values])


def _predict(sample):
    reconcile._exact(sample,('resource','actual','history'))
    _check(sample['resource'] in observer.RESOURCES,'Unknown sample resource')
    actual=reconcile._number(sample['actual'])
    h=sample['history']
    _check(type(h) is list and 1<=len(h)<=4,'Invalid forecast history')
    values=[]
    for row in h:
        _check(type(row) is list and len(row)==3,'Invalid budget slice')
        values.append(dict(zip(('net','revenue','expenses'),map(reconcile._number,row))))
    n=values[-1]['net']
    return [_score(actual,n+delta) for delta in
            (0,drift17.correction(values),forecast18.correction(values))]


def replay_examples(path,*,count,sha256):
    """Require a complete file and re-evaluate every unique trend failure."""
    file=runner.local(path)
    _check(runner.digest(file)==sha256,'Changed example archive')
    seen=set()
    with file.open(encoding='utf8') as stream:
        for line in stream:
            item=_decode(line)
            reconcile._exact(item,('case','id'))
            key=reconcile._digest(item['case'])
            _check(key==item['id'] and key not in seen,'Duplicate or damaged example')
            scores=_predict(item['case'])
            _check(not scores[2]['ok'],'Archived trend failure did not reproduce')
            seen.add(key)
    _check(len(seen)==count,'Missing forecast examples')
    return len(seen)


def _metrics(scores,late,closing_matches):
    """One resource-month. Comparisons use the same tolerance in every arm."""
    values={'compared':1,'late':int(late)}
    for name,score in zip(MODELS,scores,strict=True):
        values[name+'_failed']=int(not score['ok'])
        values[name+'_absolute']=score['abs_error']
        values[name+'_signed']=score['residual']
    for a,b in ((0,1),(0,2),(1,2)):
        name=MODELS[b]+'_vs_'+MODELS[a]
        first,last=scores[a],scores[b]
        values[name+'_fixed']=int(not first['ok'] and last['ok'])
        values[name+'_regressed']=int(first['ok'] and not last['ok'])
        values[name+'_still_failed']=int(not first['ok'] and not last['ok'])
        values[name+'_absolute_delta']=last['abs_error']-first['abs_error']
    values['trend18_misses_matching_close']=int(not scores[2]['ok'] and closing_matches)
    return values


def _finish(counter):
    n=counter['compared']
    _check(n>0,'Cannot report an empty cohort')
    out={k:round(v,6) for k,v in counter.items()}
    for name in MODELS:
        out[name+'_mae']=round(counter[name+'_absolute']/n,6)
    return out


def compare(panel,records,*,recorded=True):
    """Aggregate complete, matched monthly intervals. Never fill a missing record."""
    saved=defaultdict(list)
    for item in records:
        reconcile._exact(item,('forecast','trend','late') if recorded else ('forecast','late'))
        _check(type(item['late']) is bool,'Missing delivery evidence')
        saved[item['forecast']['run_id']].append(item)
    _check(set(saved)==set(panel) and panel,'Forecast roster mismatch')
    totals=defaultdict(Counter)
    countries=defaultdict(Counter)
    resources=defaultdict(Counter)
    cohorts=defaultdict(Counter)
    examples={}
    dates=None
    for idx,(key,(country,frames)) in enumerate(panel.items()):
        frames=reconcile.validate_snapshots(frames,key)
        _check(frames[0]['days_passed']%30==0,'Need a complete opening month')
        calendar=[f['date'] for f in frames]
        if dates is None:
            dates=calendar
        _check(calendar==dates and len(saved[key])==len(frames)-1,'Unmatched panel dates')
        for i,record in enumerate(saved[key]):
            window=frames[max(i-3,0):i+1]
            current=window[-1]
            base=reconcile.freeze_prediction(current,run_id=key)
            drift=drift17.forecast(window,base)
            trend=forecast18.forecast(window,base)
            _check(reconcile._encode(record['forecast'])==reconcile._encode(drift),
                   'Drift forecast does not match the dated history')
            if recorded:
                _check(reconcile._encode(record['trend'])==reconcile._encode(trend),
                       'Trend forecast does not match the dated history')
            # Future stock enters only after all three estimates are fixed.
            phase='first_year' if i<12 else 'after_year_one'
            late=record['late']
            for name in observer.RESOURCES:
                closing=frames[i+1]['resources'][name]
                actual=closing['stock']-current['resources'][name]['stock']
                scores=[_score(actual,f['expected'][name]) for f in (base,drift,trend)]
                metrics=_metrics(scores,late,_score(actual,closing['net'])['ok'])
                for part in ('all',phase):
                    totals[part].update(metrics)
                    countries[part,idx,country['player']].update(metrics)
                    resources[part,name].update(metrics)
                    cohorts[part,'late' if late else 'on_time'].update(metrics)
                if not scores[2]['ok']:
                    case=_sample([f['resources'][name] for f in window],name,actual)
                    _check(_predict(case)==scores,'Sample cannot replay the recorded estimates')
                    examples[reconcile._digest(case)]=case
    report=dict(phase_boundary='month 13 opening',recorded_trend=recorded,
                first_opening=dates[0],last_close=dates[-1],months=len(dates)-1,
                countries=len(panel),absolute_tolerance=ABS_TOL,relative_tolerance=REL_TOL,
                units='Aggregate absolute errors pool unlike units. Compare each resource separately.',
                totals={part:_finish(v) for part,v in totals.items()},
                delivery=[dict(phase=part,delivery=kind,**_finish(v)) for (part,kind),v in cohorts.items()])
    country_rows=[dict(phase=p,country_index=i,player=player,**_finish(v))
                  for (p,i,player),v in countries.items()]
    resource_rows=[dict(phase=p,resource=name,**_finish(v)) for (p,name),v in resources.items()]
    return report,country_rows,resource_rows,examples


def _write(destination,report,countries,resources,examples):
    dest=Path(destination)
    dest.mkdir(parents=True,exist_ok=False)
    dest=runner.local(dest,directory=True)
    for name,table in [('countries',countries),('resources',resources)]:
        with (dest/(name+'.csv')).open('x',encoding='utf8',newline='') as out:
            writer=csv.DictWriter(out,fieldnames=list(table[0]))
            writer.writeheader()
            writer.writerows(table)
    archive=dest/'examples.jsonl'
    with archive.open('xb') as out:
        for key in sorted(examples):
            out.write(reconcile._encode(dict(case=examples[key],id=key))+b'\n')
    report['examples']=dict(count=len(examples),sha256=runner.digest(archive))
    replay_examples(archive,**report['examples'])
    runner.write(dest/'report.json',report)
    return report


def export(profile,destination,*,retrospective=False):
    """Audit the local experiment before reading either forecast stream."""
    profile=runner.local(profile,directory=True)
    log=runner.local(profile/'logs/game.log')
    frozen=runner.local(profile/'panel_forecasts.jsonl')
    def receipt():
        return runner.digest(log),runner.digest(frozen)
    before=receipt()
    plan,session,*_=audit._evidence(profile)
    recorded='trend_rule' in plan
    _check('panel_rule' in plan and (recorded or retrospective),'Missing sealed trend rule')
    _check(session.get('panel') and not session.get('loss'),'Incomplete panel')
    panel=panel17.read(log.read_text('utf8',errors='replace'),plan)
    records=[_decode(line) for line in frozen.read_text('utf8').splitlines()]
    data=compare(panel,records,recorded=recorded)
    _check(before==receipt(),'Panel changed during comparison')
    data[0].update(controller=plan['params']['controller'],drift_sha256=runner.digest(drift17.__file__),
                   trend_sha256=runner.digest(forecast18.__file__))
    return _write(destination,*data)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--retrospective',action='store_true')
    args=parser.parse_args()
    result=export(args.profile,args.output,retrospective=args.retrospective)
    print(json.dumps(dict(totals=result['totals'],examples=result['examples']),indent=2))
