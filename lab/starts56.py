"""Opening observations only, including difficulty, vacancies and already committed lanes."""
import argparse
import json
import lzma
import math
from pathlib import Path
import re
from .windows56 import plan,write,source
from .industry56 import ROLES
from . import jobs24,queues24
from .industry56 import table,scalar,block
from .marketdepth56 import read_market

ROUTES={'main':'ga25an','second':'dec18n','later':'ga25dr','last':'ga25dr'}


def remaining(project):
    if project['state']=='disabled' or project['needed'] is None:
        return 0
    return max(1,math.ceil((project['needed']-(project['progress'] or 0))/30))


def environment(s,roster):
    ids=sorted(x['country_id'] for x in roster)
    pilot={x['country_id'] for x in roster if x['player']}
    if len(pilot)!=1 or len(ids)!=len(set(ids)):
        raise ValueError('ambiguous seats')
    difficulty=re.search(rb'^\s*difficulty=(\w+)$',s,re.M)[1].decode()
    if difficulty not in ('grand_admiral','ensign'):
        raise ValueError('unverified difficulty')
    text=s.decode('utf-8')
    nation=table(s,b'country')
    jobs=jobs24.read(text,ids)
    queues=queues24.read(text,ids)
    context=[]
    for cid in ids:
        vacancies=[]
        for group in ROLES[:8]:
            entries=[v.get('vacancy_upper') for p in jobs[cid]['planets']
                     for k,v in p['by_kind'].items() if k in group]
            vacancies.append(sum(n for n in entries if n is not None))
        q=queues[cid]
        pending=q['projects'] or []
        ship_queue=[p for p in pending if p['queue_type']=='ships' and remaining(p)]
        surface=[p for p in pending if p['queue_type']=='planet' and remaining(p)]
        # Already committed costs are sunk at the forecast boundary. Preserve service
        # backlog separately. No new price is assigned to the inherited items.
        def stalls(items,lanes):
            return math.ceil(sum(map(remaining,items))/max(1,lanes))
        lanes=q['slots'] or 0
        context.append(dict(vacancies=vacancies,bonus=int(cid not in pilot and difficulty=='grand_admiral'),
                            shipyards=lanes,ship_wait=stalls(ship_queue,lanes),
                            site_wait=stalls(surface,len(jobs[cid]['planets'])),
                            starbases=scalar(nation[cid],b'starbase_capacity_used'),
                            base_limit=scalar(nation[cid],b'starbase_capacity')))
    return difficulty,context


def prices(s,roster):
    ids=sorted(x['country_id'] for x in roster)
    index=read_market(s,ids,True)
    countries=table(s,b'country')
    values=[]
    for i,cid in enumerate(ids):
        traditions=block(countries[cid],b'traditions')
        fees=sum(key in traditions for key in (b'tr_logistics_4',b'tr_mercantile_insider_trading',
                                               b'tr_versatility_adaptive_programming'))
        values.append([max(5,30-10*fees),*index[i,2,:5].tolist()])
    return values


def export(node,long,out,with_market=False):
    initial=json.loads(lzma.decompress((out/'openings.xz').read_bytes()))
    if set(initial)!=set(ROUTES):
        raise ValueError('unknown opening')
    for name,entry in initial.items():
        label=ROUTES[name]
        seed=entry['source']
        date=str(entry['year'])+'.01.01'
        profile=node/'profiles'/label
        path=node/'seeds'/(seed+'.sav')
        if name=='later':
            path=profile/'monthly'/('autosave_'+date+'.sav')
        elif name=='last':
            path=long/'snapshots'/('autosave_'+date+'.sav')
        state=source((path,seed,date))
        panel=plan(node,label)['panel']
        entry['difficulty'],extra=environment(state,panel)
        if with_market:
            for fields,market in zip(extra,prices(state,panel),strict=True):
                fields['market']=market
        for seat,inputs in zip(entry['empires'],extra,strict=True):
            seat.update(inputs)
    name='opening-market.xz' if with_market else 'starts.xz'
    write(out/name,lzma.compress(json.dumps(initial,separators=(',',':')).encode()))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('node','long','out'):
        p.add_argument(arg,type=Path)
    p.add_argument('--with-market',action='store_true')
    a=p.parse_args()
    export(a.node,a.long,a.out,a.with_market)
