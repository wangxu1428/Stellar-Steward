"""4.6.2 power-projection diagnostic for private lab saves.

The initial budget in the observed day-zero starts carries one tenth of
the apparent cap. This is an empirical hypothesis for those starts only.
Only freeze_opening is a prospective operation. Endpoint reconciliation
uses actual later capacity, size and government and cannot predict them.
"""
from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_DOWN
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

from . import country17, ends18, panel17, program, runner, saveinfo
from .order_save16 import _block, _num, _one, _records, _require


def _amount(value):
    _require(type(value) in (int,float,Decimal),'non-numeric projection')
    d=Decimal(str(value))
    _require(d.is_finite() and 0<=d<10**9,'projection amount')
    return d


def _trunc(value):
    return value.quantize(Decimal('0.00001'),rounding=ROUND_DOWN)


def power(cap,used,size):
    """Return the projection component alone at the game's five-place scale."""
    _require(type(used) is int and 0<=used<10**9 and type(size) is int and
             0<size<10**9,'naval or size input')
    coverage=_trunc(min(Decimal(1),Decimal(2*used)/size))
    return _trunc(_amount(cap)*coverage)


def opening(*,date,revenue,projection,used,size):
    """Forecast the next gross influence flow using only day-zero inputs."""
    _require(date=='2200.01.01','day-zero setup required')
    gross=_amount(revenue)
    initial=_amount(projection)
    _require(0<initial<=gross,'missing or inconsistent day-zero projection')
    cap=10*initial
    return dict(assumed_cap=float(cap),
                expected_revenue=float(gross-initial+power(cap,used,size)))


def _agenda(government):
    # Ignore historical cooldown entries one level below the active agenda.
    names=re.findall(r'^\t{3}council_agenda="(\w+)"$',government,re.M)
    _require(len(names)<=1,'ambiguous council agenda')
    return bool(names and names[0] in ('agenda_display_of_power','agenda_display_of_power_forceofwill'))


def _empire(country,leaders):
    gov=_block(country,'government',2)
    authority=_one(r'^\t{3}authority="(\w+)"$',gov,'authority')
    imperial=authority=='auth_imperial'
    level=_num(leaders[_num(country,'ruler',2)],'level',2) if imperial else 0
    income=_block(_block(_block(country,'budget',2),'current_month',3),'income',4)
    segment=_block(income,'country_power_projection',5)
    projected=_amount(Decimal(_one(r'^\t{6}influence=(\d+(?:\.\d+)?)$',segment,'projection')))
    econ=ends18._economy(country)
    _require('influence' not in econ['budget_residuals'],'influence ledger')
    return dict(projection=float(projected),revenue=econ['income']['influence'],
                used=_num(country,'used_naval_capacity',2),size=_num(country,'empire_size',2),
                imperial_level=level,display_agenda=_agenda(gov))


def _snapshot(path,expected_date):
    f=runner.local(path)
    info=saveinfo.inspect_save(f,expected_version='4.6.2',expected_date=expected_date)
    _require(info['player_count']==1 and info['ironman'] is False and
             info['multiplayer'] is not True,'single-player save')
    data=f.read_bytes()
    _require(hashlib.sha256(data).hexdigest()==info['sha256'],'save changed')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        text=archive.read('gamestate').decode('utf-8-sig').replace('\r','')
    states=_records(_block(text,'country',0),1)
    leaders=_records(_block(text,'leaders',0),1)
    return info,{r['country_id']:_empire(states[r['country_id']],leaders)
                 for r in country17._parse(text)}


def freeze_opening(seed):
    """Read one seed only. Store the returned record before launching a new game."""
    info,rows=_snapshot(seed,'2200.01.01')
    out={}
    for cid,state in rows.items():
        inputs={k:state[k] for k in ('revenue','projection','used','size')}
        out[str(cid)]=dict(inputs=inputs,**opening(date=info['date'],**inputs))
    return dict(date=info['date'],seed=info['sha256'],rule=runner.digest(__file__),
                target='next_gross_influence_revenue',countries=out)


def _match(profile):
    root=runner.local(profile,directory=True)
    plan=json.loads(runner.local(root/'plan.json').read_bytes())
    _require(plan['start']==0,'nonzero start')
    seed=root/'save games/lab/seed.sav'
    _require(runner.digest(seed)==plan['params']['baseline'],'unexpected baseline')
    return root,plan,seed


def check_opening(profile,record):
    """Score an opening record. Caller tracks whether it predates the experiment."""
    root,plan,seed=_match(profile)
    _require(record==freeze_opening(seed),'opening inputs or rule changed')
    log=runner.local(root/'logs/game.log')
    result=json.loads(runner.local(root/'result.json').read_bytes())
    _require(runner.digest(log)==result['log_hash'] and result['script_alerts']==0,'damaged panel')
    panel=panel17.read(log.read_text('utf8',errors='replace'),plan)
    rows=[]
    for i,(country,frames) in enumerate(panel.values()):
        entry=record['countries'][str(country['country_id'])]
        before=frames[0]['resources']['influence']['revenue']
        _require(before==entry['inputs']['revenue'] and frames[0]['meta']['size']==entry['inputs']['size']
                 and frames[1]['days_passed']==30,'unmatched opening')
        expected=entry['expected_revenue']
        actual=frames[1]['resources']['influence']['revenue']
        rows.append(dict(country_index=i,expected=expected,observed=actual,
                         prior=before,residual=round(actual-expected,6)))
    return rows


def recompute(first,last):
    """Diagnostic counterfactual. Both monthly snapshots are already known."""
    cap=_amount(first['projection'])*10
    # Common/governments/councilors/00_councilors.txt and
    # common/council_agendas/00_council_agendas_ethics.txt.
    level=Decimal('0.25')*(last['imperial_level']-first['imperial_level'])
    agenda=Decimal('0.25')*(last['display_agenda']-first['display_agenda'])
    naive=power(cap,last['used'],last['size'])
    adjusted=power(cap+level+agenda,last['used'],last['size'])
    actual=_amount(last['projection'])
    return dict(used=last['used'],size=last['size'],initial_cap=float(cap),
                imperial_level_effect=float(level),agenda_effect=float(agenda),
                fixed_cap_projection=float(naive),adjusted_projection=float(adjusted),
                observed_projection=float(actual),residual=float(actual-adjusted))


def check_endpoint(profile):
    root,plan,seed=_match(profile)
    date=program.date(plan['stop']+1)
    saves=list((root/'save games').glob('*/autosave_'+date+'.sav'))
    _require(len(saves)==1,'need a single post-settlement autosave')
    _,start=_snapshot(seed,'2200.01.01')
    _,end=_snapshot(saves[0],date)
    _require(set(start)==set(end),'country roster changed')
    return dict(kind='observed_endpoint_reconstruction',date=date,
                rows=[dict(country_index=i,**recompute(start[cid],end[cid]))
                      for i,cid in enumerate(start)])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    freeze=sub.add_parser('freeze')
    freeze.add_argument('seed',type=Path)
    freeze.add_argument('new_file',type=Path)
    score=sub.add_parser('score')
    score.add_argument('profile',type=Path)
    score.add_argument('record',type=Path)
    sub.add_parser('endpoint').add_argument('profile',type=Path)
    args=parser.parse_args()
    if args.action=='freeze':
        runner.write(args.new_file,freeze_opening(args.seed))
    elif args.action=='score':
        rows=check_opening(args.profile,json.loads(runner.local(args.record).read_bytes()))
        print(json.dumps(dict(kind='opening_replay',timing_proven=False,rows=rows),indent=2))
    else:
        print(json.dumps(check_endpoint(args.profile),indent=2))
