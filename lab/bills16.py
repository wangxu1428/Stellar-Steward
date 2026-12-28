"""Recover evidenced payments, then forecast a *repeat of the same experiment*.

A price alone is never evidence. Day-one events after the monthly pulse
belong to the new month. Untagged spending is left in the residual.
"""
import json
from collections import Counter
from . import orders16, program, reconcile
from .runner import local,digest
from .order_save16 import inspect_orders


def match(days,frames,prices):
    """Daily debits joined to a station order or a unique timed completion."""
    pulses={f['days_passed']:f for f in frames}
    changes={d['days_passed']:d for d in orders16.changes(days)}
    observed=[]
    for i,d in enumerate(days):
        t=d['days_passed']
        if t>=frames[-1]['days_passed'] or t-t%30 not in pulses:
            continue
        def debit(resource):
            # The pulse can precede payments on day 1. Never subtract a
            # net-income estimate from a measured intra-day stock change.
            before=(pulses[t]['resources'][resource]['stock'] if t in pulses
                    else days[i-1]['stock'][resource])
            return round(before-d['stock'][resource],5)
        candidates=[]
        for kind in ('research_station','mining_station'):
            flag='constructing_'+kind
            hits=sum(s['action']=='ship_order' and s['detail']==flag for s in d['signals'])
            if hits==1 and changes.get(t,{}).get('count_delta',{}).get(flag)==1:
                candidates.append((kind,'station_order',None))
        for kind,spec in prices.items():
            if 'days' not in spec:
                continue
            end=t+spec['days']
            final=changes.get(end)
            if not final:
                continue
            if kind=='constructor':
                ok=(final['count_delta'].get('constructor')==1 and
                    final['signals'].count(dict(action='ship_built',detail=kind))==1)
            elif kind.startswith('d_'):
                ok=(final['count_delta'].get('colonies_with_'+kind)==-1 and
                    final['signals'].count(dict(action='blocker_cleared',detail='any'))==1)
            else:
                continue
            if ok:
                candidates.append((kind,'timed_completion',program.date(end)))
        usage=Counter(prices[k]['resource'] for k,_,_ in candidates)
        for kind,source,completion in candidates:
            spec=prices[kind]
            resource=spec['resource']
            charge=spec.get('with_space_miner_only',spec['base'])
            if usage[resource]!=1 or charge<=0 or abs(debit(resource)-charge)>0.0001:
                continue
            observed.append(dict(date=d['date'],month=program.date(t-t%30),resource=resource,
                                 cost=charge,kind=kind,evidence=source,completion=completion))
    return observed


def keyed(bills):
    totals={}
    for bill in bills:
        costs=totals.setdefault(bill['month'],{})
        name=bill['resource']
        costs[name]=costs.get(name,0)+bill['cost']
    return totals


def capture(profile,game):
    from .audit import _evidence
    plan,session,frames,_,_,_,meta,forecasts,_=_evidence(profile)
    if plan['template']!='orders' or session['loss'] or plan['start']%30:
        raise ValueError('Need complete orders experiment beginning on a monthly pulse')
    text=local(profile/'logs/game.log').read_text('utf8',errors='replace')
    trace=orders16.parse_orders(text,plan['run_id'],start=plan['start'],stop=plan['stop'])
    base=inspect_orders(local(profile/'save games/lab/seed.sav'),game)
    payments=match(trace,frames,base['reference_prices'])
    return plan,meta,frames,forecasts,payments


def prior(node,source,params):
    """Use only an already completed clean run with identical baseline and controller."""
    if not program._ID.fullmatch(source) or params['random']!='saved':
        raise ValueError('Need a named run with saved randomness')
    path=local(node/'profiles'/source,directory=True)
    plan,meta,frames,forecasts,charges=capture(path,node/'bin')
    if plan['params']!=params or plan.get('prior') or not charges:
        raise ValueError('Empty or mismatched prior, or chained calibration')
    return dict(source=source,log=digest(path/'logs/game.log'),schedule=keyed(charges),
                code=digest(__file__),build=meta['deps']['exe'])


def shadow(frame,model,tag):
    costs=model['schedule'].get(frame['date'],{})
    return reconcile.freeze_prediction(frame,run_id=tag,deltas={
        k:frame['resources'][k]['net']-amount for k,amount in costs.items()})


def score(profile,node):
    """Read both sealed forecast streams. Never replace original residuals."""
    plan,meta,frames,original,charges=capture(profile,node/'bin')
    model=plan['prior']
    if (model['source']==plan['run_id'] or model['build']!=meta['deps']['exe'] or
            model!=prior(node,model['source'],plan['params'])):
        raise ValueError('Forecast inputs changed')
    rows=[json.loads(l) for l in local(profile/'forecasts.jsonl').read_text('utf8').splitlines()]
    predictions=[r['shadow'] for r in rows]
    if predictions!=[shadow(f,model,plan['run_id']) for f in frames[:-1]]:
        raise ValueError('Shadow forecast changed')
    baseline=reconcile.reconcile(frames,meta,predictions=original)
    test=reconcile.reconcile(frames,meta,predictions=predictions,fixture_dir=profile/'shadow-regressions')
    def summary(data):
        return dict(compared=data['compared'],failed=data['failed'],
                    absolute_by_resource={k:round(sum(r['abs_error'] for r in data['rows']
                        if r['resource']==k),6) for k in ('energy','minerals','alloys')})
    return dict(baseline=summary(baseline),shadow=summary(test),
                regressions=sum(a['ok'] and not b['ok'] for a,b in zip(baseline['rows'],test['rows'],strict=True)),
                late=sum(r['next_in_buffer'] for r in rows),same_opening=True,charges=charges,
                matched_schedule=keyed(charges)==model['schedule'],deployed=False)
