"""Fixed resource choices from the five-country development galaxy.

Score the ten-year evaluation galaxy separately. The selection is offline
and uses only the opening snapshot plus two time-stamped forecasts. No
outcome-dependent switches. Keep failures and regressions in both directions.
"""
from collections import Counter
import json
from . import observer, panel17, projection18, residual18, runner

SPLIT=('trade','consumer_goods','food')
NET=('energy','minerals')


def select(name,opening,old,new,projection=None):
    if name not in observer.RESOURCES:
        raise ValueError('Unobserved resource')
    if name=='influence' and projection is not None:
        if abs(projection['inputs']['revenue']-opening['revenue'])>1e-5:
            raise ValueError('Mismatched power projection')
        return opening['net']+projection['expected_revenue']-opening['revenue']
    if name in SPLIT:
        return old
    if name in NET:
        return new
    return opening['net']


def status(scores):
    failures=[not s['ok'] for s in scores]
    return dict(compared=1,opening=int(failures[0]),split=int(failures[1]),
                net=int(failures[2]),mixed=int(failures[3]),
                repaired=int(failures[1] and not failures[3]),
                regressed=int(not failures[1] and failures[3]))


def analyze(profile):
    """Use on a complete, audited profile. Re-validate sealed forecasts."""
    record=projection18.freeze_opening(profile/'save games/lab/seed.sav')
    projection18.check_opening(profile,record)
    plan=json.loads(runner.local(profile/'plan.json').read_bytes())
    log=runner.local(profile/'logs/game.log').read_text('utf8',errors='replace')
    panel=panel17.read(log,plan)
    rows=[json.loads(s) for s in runner.local(profile/'panel_forecasts.jsonl').read_text('utf8').splitlines()]
    residual18.compare(panel,rows,recorded=True)
    by_resource={k:Counter() for k in observer.RESOURCES}
    groups={'all':Counter(),'after_year_one':Counter()}
    by_country={}
    for n,(key,(country,frames)) in enumerate(panel.items()):
        first=record['countries'][str(country['country_id'])]
        journal=[r for r in rows if r['forecast']['run_id']==key]
        by_country[str(n)]=Counter()
        for i,row in enumerate(journal):
            for k in observer.RESOURCES:
                start=frames[i]['resources'][k]
                old,new=(row[q]['expected'][k] for q in ('forecast','trend'))
                estimate=select(k,start,old,new,first if i==0 else None)
                observed=frames[i+1]['resources'][k]['stock']-start['stock']
                changes=status([residual18._score(observed,v) for v in (start['net'],old,new,estimate)])
                changes['late']=int(row['late'])
                groups['all'].update(changes)
                if i>=12:
                    groups['after_year_one'].update(changes)
                by_country[str(n)].update(changes)
                by_resource[k].update(changes)
    return dict(mode='offline_replay',model=runner.digest(__file__),baseline=record['seed'],
                totals=groups,by_country=by_country,resources=by_resource)


if __name__=='__main__':
    from argparse import ArgumentParser
    from pathlib import Path
    p=ArgumentParser(description=__doc__)
    p.add_argument('profile',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    result=analyze(args.profile)
    runner.write(args.output,result)
    print(json.dumps(result['totals']))
