"""Estimate the first mineral income of stations commissioned during a repeat.

Only a previous, completed annual experiment supplies expected commissioning
dates. Cost-only and original forecasts remain independently replayable.
"""
import json
import re
from . import bills16, program, reconcile
from .runner import local,digest
from .order_save16 import inspect_orders,_one


def production(records,begin,end,miners,definitions,traits,events):
    trait=_one(r'^trait_ruler_space_miner\s*=\s*\{([\s\S]*?)^\}',traits,'space miner')
    boost=float(_one(r'station_gatherers_produces_mult\s*=\s*(-?[\d.]+)',trait,'mining output'))
    rows=[]
    for station in records:
        t=program.day(station['date'])
        name=station['deposit']
        if not (begin<t<end and t%30 and re.fullmatch(r'd_minerals_\d+',name)):
            continue
        # Skip ambiguous multi-commission dates and initial stations.
        if events.count(station['date'])!=1 or sum(x['date']==station['date'] for x in records)!=1:
            continue
        definition=_one('^'+name+r'\s*=\s*\{([\s\S]*?)^\}',definitions,name)
        output=_one(r'\bproduces\s*=\s*\{\s*minerals\s*=\s*(\d+(?:\.\d+)?)\s*\}',definition,'ore')
        rows.append(dict(date=station['date'],month=program.date(t-t%30),deposit=name,
                         base=float(output),assumed_bonus=boost*miners,
                         minerals=round(float(output)*(1+boost*miners),6)))
    return rows


def learn(node,model):
    path=local(node/'profiles'/model['source'],directory=True)
    plan=json.loads(local(path/'plan.json').read_bytes())
    if plan['stop']%360:
        return None
    saves=local(path/'save games',directory=True)
    name='autosave_'+program.date(plan['stop']+1)+'.sav'
    files=list(saves.glob('*/'+name))
    if len(files)!=1:
        return None
    f=local(files[0])
    game=node/'bin'
    final=inspect_orders(f,game)
    start=inspect_orders(local(saves/'lab/seed.sav'),game)
    if (final['date']!=program.date(plan['stop']+1) or
            final['space_miner_councillors']!=start['space_miner_councillors']):
        return None
    log=local(path/'logs/game.log').read_text('utf8',errors='replace')
    samples=bills16.orders16.parse_orders(log,model['source'],start=plan['start'],stop=plan['stop'])
    events=[d['date'] for d in bills16.orders16.changes(samples)
            if d['count_delta'].get('mining_station')==1
            for s in d['signals'] if s['action']=='building_mining_station']
    def script(fn):
        return re.sub(r'#[^\n]*','',(game/'common'/fn).read_text('utf-8-sig'))
    rows=production(final['mines'],plan['start'],plan['stop'],start['space_miner_councillors'],
                    script('deposits/01_orbital_deposits.txt'),script('traits/00_scientist_traits.txt'),events)
    return dict(output=rows,save=digest(f),code=digest(__file__)) if rows else None


def forecast(frame,plan):
    tag=plan['run_id']
    charges=bills16.shadow(frame,plan['prior'],tag)
    totals=charges['deltas'].copy()
    gain=sum(r['minerals'] for r in plan['commission']['output'] if r['month']==frame['date'])
    if gain:
        totals['minerals']=charges['expected']['minerals']+gain
    return reconcile.freeze_prediction(frame,run_id=tag,deltas=totals)


def verify(profile,plan,frames,meta):
    if learn(profile.parent.parent,plan['prior'])!=plan['commission']:
        raise ValueError('Changed production model')
    forecasts=[json.loads(row)['commission'] for row in local(profile/'forecasts.jsonl').read_text('utf8').splitlines()]
    if forecasts!=[forecast(f,plan) for f in frames[:-1]]:
        raise ValueError('Unexpected production forecast')
    report=reconcile.reconcile(frames,meta,predictions=forecasts)
    targets=[dict(month=row['start'],resource=row['resource'],error=round(row['abs_error'],6),ok=row['ok'])
             for row in report['rows'] if row['resource'] in plan['prior']['schedule'].get(row['start'],{})]
    return dict(failed=report['failed'],compared=report['compared'],payments=targets,
                production=plan['commission']['output'])
