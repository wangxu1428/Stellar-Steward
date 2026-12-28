"""Rank candidate plans with explicit trade, recovery and strategic opportunity costs."""
import argparse
from pathlib import Path
import json
import math
from .rules30 import compile_rules,Empire,effects,static_shortages
from .economy30 import price_changes,exchange,Quote


def evaluate(table,static,plan,values,objective):
    # All changes share the same horizon. Exposure covers non-ledger effects only.
    stock=dict(plan['stock'])
    wallet=plan['wallet']
    items=[]
    totals=dict(strategic=0.,modifiers=0.,recovery=0.,cash=0.,consumption=0.,external=0.)
    unknown=set()
    for step in plan['months']:
        quotes={k:Quote(**v) for k,v in step.get('quotes',{}).items()}
        orders=step.get('orders',{})
        before=wallet
        stock,wallet,charges=exchange(stock,wallet,quotes,orders,step.get('floors'))
        totals['cash']+=wallet-before
        for key,flow in step.get('flow',{}).items():
            if key=='trade':
                raise ValueError('Use wallet_flow for the trade balance')
            stock[key]=stock.get(key,0)+flow
        wallet+=step.get('wallet_flow',0.)
        totals['cash']+=step.get('wallet_flow',0.)
        if not math.isfinite(wallet) or wallet<0:
            raise ValueError('Unfunded currency commitment')
        for name,qty in stock.items():
            if not math.isfinite(qty):
                raise ValueError('Invalid flow')
            if qty<0:
                # Do not reward inventory clipping or treat shortfall as a free input.
                liability=step.get('replacement',{}).get(name)
                if liability is None or liability<values[name]:
                    raise ValueError('Require explicit cover value for unmet expense')
                totals['consumption']+=qty*liability
                stock[name]=0.
        if 'empire' in step:
            totals['strategic']+=price_changes(plan['baseline_empire'],step['empire'],objective)['change']
        if step.get('recovery_cost',0)<0:
            raise ValueError('Negative restoration cost')
        totals['recovery']-=step.get('recovery_cost',0)
        totals['external']+=step.get('external_value',0)
        for name in set(step.get('static_shortages',[])):
            for k,v in static[name].items():
                if k not in plan['exposure']:
                    unknown.add(k)
                totals['modifiers']+=v*plan['exposure'].get(k,0.)
        items.append(dict(wallet=wallet,stock=stock.copy(),charges=charges))
    if not items:
        raise ValueError('Expected at least one month')
    progress={}
    for res,deficit in plan.get('active',{}).items():
        months=[]
        for step,row in zip(plan['months'],items):
            income,expense=step['ledger'][res]
            if not math.isclose(income-expense,step.get('flow',{}).get(res,0),abs_tol=1e-6):
                raise ValueError('Inconsistent post-modifier flow')
            # Test on the actual post-trade, post-flow stock.
            months.append(dict(income=income,expense=expense,observed=row['stock'][res]))
        from .deficit29 import Pulse,delta
        p=deficit['progress']
        path=[]
        for m in months:
            if p is None or p>=100:
                break
            for modifiers in effects(table,res,p,deficit['option']):
                for k,v in modifiers.items():
                    if k not in plan['exposure']:
                        unknown.add(k)
                    totals['modifiers']+=v*plan['exposure'].get(k,0.)
            p=None if p==0 else max(0,min(100,p+float(delta(Pulse(m['observed'],m['income'],m['expense'])))))
            path.append(p)
        if p is not None:
            k='default_cost' if p==100 else 'remaining_cost'
            if k not in deficit:
                unknown.add(res+'.'+k)
            elif deficit[k]<0:
                raise ValueError('Negative terminal liability')
            else:
                totals['recovery']-=deficit[k]
        progress[res]=path
    for key,qty in stock.items():
        change=qty-plan['stock'].get(key,0)
        if change and key not in values:
            unknown.add(key)
        totals['consumption']+=change*values.get(key,0)
    if not all(math.isfinite(x) for x in totals.values()):
        raise ValueError('Invalid valuation')
    return dict(name=plan['name'],value=sum(totals.values()),components=totals,missing=sorted(unknown),
                progress=progress,months=items)


def rank(game,spec):
    emp=Empire(**spec['empire'])
    table=compile_rules(game,emp)
    static=static_shortages(game)
    base=spec['plans'][0]
    rows=[]
    for plan in spec['plans']:
        if (len(plan['months'])!=len(base['months']) or plan['stock']!=base['stock']
            or plan['wallet']!=base['wallet'] or plan.get('baseline_empire')!=base.get('baseline_empire')):
            raise ValueError('Match horizon and initial balances')
        if not math.isclose(spec['values'].get('trade',1),1):
            raise ValueError('Use trade as numeraire')
        rows.append(evaluate(table,static,plan,spec['values'],spec.get('objective')))
    ranked=sorted(rows,key=lambda r:-r['value'])
    return dict(recommend=None if any(x['missing'] for x in rows) else ranked[0]['name'],rows=ranked)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('game',type=Path)
    cli.add_argument('spec',type=Path)
    args=cli.parse_args()
    print(json.dumps(rank(args.game,json.loads(args.spec.read_text('utf8'))),allow_nan=False))
