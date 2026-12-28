"""Anonymous 4.6.2 staffing snapshot. Read only the actual endpoint.

python -B -m lab.staffing18 autosave.sav --out staffing.json

All numbers are native save units. Bounded capacity is a screening ceiling,
never evidence of worker eligibility, unemployment, or permitted resettlement.
The current capital can differ from the founder species' home planet.
"""
import argparse
from collections import Counter
import hashlib
import io
import json
import math
from pathlib import Path
import re
import zipfile

from .country17 import _parse as _identities
from .ends18 import _indices,_kind
from .order_save16 import _block,_lookup,_num,_records,_require
from .saveinfo import inspect_save


def _value(text,key,depth=2,optional=False):
    hits=re.findall('^'+'\t'*depth+re.escape(key)+r'=([^\n]*)$',text,re.M)
    if optional and not hits:
        return None
    _require(len(hits)==1 and re.fullmatch(r'-?\d+(?:\.\d+)?',hits[0]),key)
    number=float(hits[0])
    _require(math.isfinite(number),key)
    return int(number) if number.is_integer() else number


def _job(text,cid):
    _require(_num(text,'planet',2)==cid,'job on wrong colony')
    assigned={}
    if re.search(r'^\t\tpop_groups=',text,re.M):
        block=_block(text,'pop_groups',2)
        pairs=re.findall(r'^\t{4}pop_group=(\d+)\n\t{4}amount=(\d+)$',block,re.M)
        _require(len(pairs)==len(re.findall(r'^\t{4}pop_group=',block,re.M))==
                 len(re.findall(r'^\t{4}amount=',block,re.M)),'job assignments')
        assigned={int(k):int(v) for k,v in pairs}
        _require(len(assigned)==len(pairs),'duplicate assignment on a job')
    count=sum(assigned.values())
    limit,maximum,work,auto,auto_limit=(_value(text,k) for k in (
        'workforce_limit','max_workforce','workforce','automated_workforce','automated_workforce_limit'))
    _require(all(v>=0 or v==-1 for v in (limit,maximum,work,auto,auto_limit)),
             'workforce sentinel')
    bounded=limit>=0 and maximum>=0
    cap=min(limit,maximum) if bounded else 0
    # The automated labor limit is not actual labor. A workforce value may
    # already include the automated share. A bonus is not a vacant position.
    occupied=max(work,count+max(0,auto))
    unknown=bounded and (auto<0 or work<0)
    return dict(kind=_kind(text),assigned=count,groups=assigned,bounded=bounded,
                automated=max(0,auto),effective_capacity=cap,
                restricted_capacity=maximum-cap if bounded else 0,
                vacancy_upper=max(0,cap-occupied) if not unknown else 0,
                unknown=unknown,over_capacity=bounded and occupied>cap)


def _housing(text):
    total,usage,free=(_value(text,k,optional=True) for k in
                      ('total_housing','housing_usage','free_housing'))
    if total is not None and usage is not None:
        residual=total-usage
        if free is None and abs(residual)<.0001:
            free=0
        if free is not None:
            _require(abs(residual-free)<.0001,'housing identity')
    return dict(total_housing=total,housing_usage=usage,free_housing=free)


def _founder_home(country,species):
    ref=_value(country,'founder_species_ref',optional=True)
    if ref in (None,4294967295):
        return None
    origin=_lookup(species,ref)
    if not re.search(r'^\t\thome_planet=',origin,re.M):
        return None
    home=_block(origin,'home_planet',2)
    if not re.search(r'^\t\t\ttype=planet$',home,re.M):
        return None
    ref=_num(home,'reference',3)
    return ref if ref!=4294967295 else None


def _planet(idx,cid,country,capital,home):
    planet,owner=_lookup(idx['location'],cid)
    _require(owner==country,'owner does not match owned_planets')
    colony=_lookup(idx['colony'],cid)
    number=_num(colony,'num_pops',2)
    reported=_value(colony,'civilian',optional=True)
    group_sizes={}
    for gid in _indices(colony,'pop_groups'):
        group=_lookup(idx['pop_groups'],gid)
        _require(_num(group,'planet',2)==cid,'group on wrong colony')
        group_sizes[gid]=_num(group,'size',2)
    _require(sum(group_sizes.values())==number,'population conservation')
    assigned=Counter()
    jobs=[]
    for jid in _indices(colony,'pop_jobs'):
        job=_job(_lookup(idx['pop_jobs'],jid),cid)
        assigned.update(job.pop('groups'))
        jobs.append(job)
    _require(all(v<=_lookup(group_sizes,k) for k,v in assigned.items()),'group overassignment')
    by_kind=Counter()
    openings=Counter()
    for j in jobs:
        by_kind[j['kind']]+=j['assigned']
        if j['vacancy_upper']:
            openings[j['kind']]+=j['vacancy_upper']
    housing=_housing(colony)
    risks=[]
    gap=number-sum(assigned.values())
    if gap:risks.append('unreconciled_assignments')
    if housing['free_housing'] is None:risks.append('unknown_housing')
    elif housing['free_housing']<=0:risks.append('no_housing_headroom')
    if any(j['unknown'] for j in jobs):risks.append('unknown_workforce_excluded')
    if any(j['over_capacity'] for j in jobs):risks.append('above_effective_limit')
    if not openings:risks.append('no_confirmed_bounded_capacity')
    else:risks.append('eligibility_not_verified')
    return dict(colony_id=cid,is_capital=cid==capital,
                founder_homeworld=planet==home if home is not None else None,
                num_pops=number,assigned=sum(assigned.values()),assignment_gap=gap,
                reported_civilian=reported,civilian=by_kind['civilian'],
                maintenance_drone=by_kind['maintenance_drone'],
                excluded_unbounded=sum(not j['bounded'] for j in jobs),
                excluded_unknown=sum(j['unknown'] for j in jobs),
                automated=sum(j['automated'] for j in jobs),
                effective_capacity=sum(j['effective_capacity'] for j in jobs),
                restricted_capacity=sum(j['restricted_capacity'] for j in jobs),
                vacancy_upper=sum(openings.values()),vacancies_by_job=dict(openings),
                risks=risks,**housing)


def _summary(rows):
    result={k:sum(row.get(k) or 0 for row in rows) for k in
            ('num_pops','assigned','assignment_gap','reported_civilian','civilian',
             'maintenance_drone','excluded_unbounded','excluded_unknown','automated',
             'effective_capacity','restricted_capacity','vacancy_upper')}
    free=[r['free_housing'] for r in rows if r['free_housing'] is not None]
    openings=Counter()
    for row in rows:
        openings.update(row.get('vacancies_by_job',{}))
    # Spare housing on a different world cannot cancel a local shortage.
    result.update(worlds=len(rows),overcrowded_worlds=sum(f<0 for f in free),
                  housing_unknown=len(rows)-len(free),housing_shortage=round(sum(-f for f in free if f<0),6),
                  housing_surplus=round(sum(f for f in free if f>0),6),
                  civilian_field_absent=sum(r.get('reported_civilian') is None for r in rows),
                  vacancies_by_job=dict(openings),
                  vacancy_with_housing=sum(r.get('vacancy_upper',0) for r in rows
                                           if (r['free_housing'] or 0)>0))
    return result


def _country(row,idx):
    key=row['country_id']
    body=_lookup(idx['country'],key)
    capital=_num(body,'capital',2)
    home=_founder_home(body,idx['species_db'])
    planets=[_planet(idx,c,key,capital,home) for c in _indices(body,'owned_planets')]
    current=[p for p in planets if p['is_capital']]
    _require(len(current)==1,'missing capital')
    return dict(country_id=key,player=row['player'],origin=row['origin'],authority=row['authority'],
                colonies=len(planets),founder_homeworld_owned=(any(p['founder_homeworld'] for p in planets)
                                                              if home is not None else None),
                total=_summary(planets),capital=_summary(current),
                other=_summary([p for p in planets if not p['is_capital']]),planets=planets)


def snapshot(save_path):
    info=inspect_save(save_path,expected_version='4.6.2')
    _require(info['player_count']==1 and info['ironman'] is False
             and info['multiplayer'] is not True,'single player')
    blob=Path(save_path).read_bytes()
    _require(hashlib.sha256(blob).hexdigest()==info['sha256'],'save changed')
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        text=archive.read('gamestate').decode('utf8').replace('\r\n','\n')
    idx={name:_records(_block(text,name,0),1)
         for name in ('country','colony','pop_groups','pop_jobs','species_db')}
    records=_records(_block(_block(text,'planets',0),'planet',1),2)
    idx['location']={}
    for number,planet in records.items():
        cid=_value(planet,'colony',3,optional=True)
        if cid in (None,4294967295):
            continue
        _require(cid not in idx['location'],'duplicate colony location')
        idx['location'][cid]=(number,_value(planet,'owner',3,optional=True))
    countries=[_country(row,idx) for row in _identities(text)]
    planets=[p for c in countries for p in c['planets']]
    return dict(date=info['date'],version=info['version'],sha256=info['sha256'],
                countries=countries,total=_summary(planets),
                scope='Living ordinary countries. Native save units. No unemployment or eligibility inference.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('save',type=Path)
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    payload=json.dumps(snapshot(args.save),indent=2,allow_nan=False)
    if args.out:
        with args.out.open('x',encoding='utf8') as f:
            f.write(payload+'\n')
    else:
        print(payload)
