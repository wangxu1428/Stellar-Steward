"""Fit observable monthly proxies from one arm. Freeze before evaluating another."""
from collections import Counter
from statistics import median
from pathlib import Path
import argparse
import json
import math

CARDS=('tech_physics_1','tech_administrative_ai','tech_mining_1',
       'tech_power_plant_2','tech_alloys_1')


def mask(cards):
    if len(set(cards))!=len(cards):
        raise ValueError('Duplicate offer')
    return sum(1<<CARDS.index(c) for c in cards)


def transitions(rows):
    # The first menu is left-censored. A disappearance is a change too.
    menus=[mask(x['investment']['cards']) for x in rows]
    return [(i,m) for i,m in enumerate(menus) if i and menus[i-1]!=m]


def extract(months,decisions,log):
    if len(months)!=241 or len(set(m['date'] for m in months))!=241:
        raise ValueError('Expected full campaign')
    actions={}
    for line in log.splitlines():
        if 'SSTWAR19|' not in line:
            continue
        key,date,_,mode=line.split('SSTWAR19|')[1].strip().split('|')
        if (key,date) in actions or key not in decisions:
            raise ValueError('Duplicate or unmatched pulse')
        actions[key,date]=mode
    offers=Counter()
    gaps,spells,drains,flows,science,starts=[],[],[],[],[],[]
    if len(set(d['country_id'] for d in decisions.values()))!=len(decisions):
        raise ValueError('Duplicate country')
    for key,decision in decisions.items():
        cid=str(decision['country_id'])
        rows=[m['rows'][cid] for m in months]
        changes=transitions(rows)
        offers.update(m for i,m in changes)
        gaps.extend(b[0]-a[0] for a,b in zip(changes,changes[1:]))
        span=0
        for i,row in enumerate(rows[:-1]):
            net=row['net']
            flows.append(net['alloys'])
            science.append(sum(net[x+'_research'] for x in ('engineering','physics','society')))
            if actions[key,months[i]['date']]=='war':
                if not span:
                    starts.append(i)
                span+=1
                # All non-flow use during the signal, not attributed battle damage.
                spent=row['stock']['alloys']+net['alloys']-rows[i+1]['stock']['alloys']
                drains.append(max(0,spent))
            elif span:
                spells.append(span)
                span=0
        if span:
            raise ValueError('Right-censored war signal')
    if len(actions)!=240*len(decisions):
        raise ValueError('Unexpected coverage')
    return dict(empires=len(decisions),offers=dict(sorted(offers.items())),changes=sum(offers.values()),
        gap=median(gaps),war_start=starts,war_span=spells,war_months=len(drains),
        gross_use=round(sum(drains)/len(drains),3) if drains else None,
        alloy=round(median(flows),3),science=round(median(science),3))


def compare(fit,test):
    # Total variation of observed menu frequencies. No hidden deck inference.
    def tv(base):
        return round(sum(abs(base.get(i,0)/sum(base.values())-
                         test['offers'].get(i,0)/test['changes']) for i in range(32))/2,5)
    return dict(menu_tv=tv(fit['offers']),uniform_tv=tv({i:1 for i in range(32)}),
                span_error=median(test['war_span'])-median(fit['war_span']),
                use_error=round(test['gross_use']-fit['gross_use'],3))


def read(profile,history):
    from lab.invest25 import readings
    plan=json.loads((profile/'plan.json').read_text('utf-8-sig'))
    log=readings((profile/'logs/game.log').read_text('utf8'),plan)
    return extract(json.loads(history.read_text('utf8'))['months'],plan['decisions'],log)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('paths',nargs=4,type=Path)
    p,h,q,g=cli.parse_args().paths
    if p.resolve()==q.resolve() or g.resolve()==h.resolve():
        cli.error('Supply disjoint arms')
    fit=read(p,h)
    test=read(q,g)
    print(json.dumps(dict(fit=fit,test=test,comparison=compare(fit,test))))
