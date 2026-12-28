"""Independent country outcomes in a lab text save, at its actual save date.

Read only the standard 4.6.2 tab-indented format. Do not assign outcomes
to missing months or to an empire that disappeared between checkpoints.
"""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import io
import json
import math
import re
import zipfile

from .country17 import _parse as _identities
from .order_save16 import _block, _fleet_counts, _lookup, _num, _one, _records, _require
from .saveinfo import inspect_save


def _indices(text,key):
    ids=[int(k) for k in _block(text,key,2).split()]
    _require(len(ids)==len(set(ids)),key+' duplicate')
    return ids


def _kind(text):
    return _one(r'^\t\ttype="([A-Za-z0-9_]+)"$',text,'asset type')


def _budget_column(text,depth):
    # Keys repeat in different economic categories. Preserve their signs.
    entries=Counter()
    for line in text.splitlines():
        if not line.strip() or not line.startswith('\t'*depth):
            continue
        m=re.fullmatch('\t'*depth+r'([a-zA-Z0-9_]+)=(-?[0-9]+(?:\.[0-9]+)?)',line)
        _require(m and math.isfinite(float(m[2])),'budget entry')
        entries[m[1]]+=float(m[2])
    return {key:round(value,6) for key,value in sorted(entries.items())}


def _economy(country):
    # The day-two autosave carries the day-one pulse under current_month.
    budget=_block(_block(country,'budget',2),'current_month',3)
    out={key:_budget_column(_block(budget,field,4),6)
         for key,field in (('income','income'),('expenses','expenses'),('net','balance'))}
    _require(out['income'] and out['net'],'no current budget')
    keys=set().union(*(x.keys() for x in out.values()))
    out['budget_residuals']={}
    for k in sorted(keys):
        delta=out['income'].get(k,0)-out['expenses'].get(k,0)-out['net'].get(k,0)
        if abs(delta)>0.0001:
            out['budget_residuals'][k]=round(delta,6)
    economy=_block(_block(country,'modules',2),'standard_economy_module',3)
    out['stock']=_budget_column(_block(economy,'resources',4),5)
    return out


def _research(tech):
    names=re.findall(r'^\t\t\ttechnology="([\w.-]+)"$',tech,re.M)
    levels=re.findall(r'^\t\t\tlevel=(\d+)$',tech,re.M)
    _require(len(names)==len(levels)==len(set(names)) and all(int(k)>0 for k in levels),
             'researched tech levels')
    _require(len(names)==len(re.findall(r'^\t\t\ttechnology=',tech,re.M)),'tech identifier')
    return dict(tech_count=len(names),tech_levels=sum(map(int,levels)))


def _settlements(country,index):
    jobs=Counter()
    buildings=Counter()
    districts=Counter()
    pops=0
    for cid in _indices(country,'owned_planets'):
        colony=_lookup(index['colony'],cid)
        pops+=_num(colony,'num_pops',2)
        for k in _indices(colony,'buildings_cache'):
            buildings[_kind(_lookup(index['buildings'],k))]+=1
        for k in _indices(colony,'districts'):
            district=_lookup(index['districts'],k)
            districts[_kind(district)]+=_num(district,'level',2)
        for k in _indices(colony,'pop_jobs'):
            job=_lookup(index['pop_jobs'],k)
            _require(_num(job,'planet',2)==cid,'wrong colony for job')
            if '\t\tpop_groups=' in job:
                # workforce can be -1 or include automatic labor. These are
                # actual assigned population units, including civilians.
                group=_block(job,'pop_groups',2)
                amounts=re.findall(r'^\t{4}amount=(\d+)$',group,re.M)
                _require(len(amounts)==len(re.findall(r'^\t{4}pop_group=',group,re.M)),
                         'job assignments')
                count=sum(map(int,amounts))
                if count:jobs[_kind(job)]+=count
    return dict(num_pops=pops,jobs=dict(jobs),assignment_gap=pops-sum(jobs.values()),
                buildings=dict(buildings),districts=dict(districts))


def _empire(row,index):
    country=_lookup(index['country'],row['country_id'])
    power=float(_one(r'^\t\tmilitary_power=(\d+(?:\.\d+)?)$',country,'military power'))
    _require(math.isfinite(power),'military power')
    owned=_block(_block(country,'fleets_manager',2),'owned_fleets',3)
    refs=[int(k) for k in re.findall(r'^\t+fleet=(\d+)$',owned,re.M)]
    _require(len(refs)==len(set(refs)),'duplicate fleet')
    ships=_fleet_counts(index['fleet'],refs)
    return dict(**row,military_power=power,used_naval_capacity=_num(country,'used_naval_capacity',2),
                empire_size=_num(country,'empire_size',2),military_ships=ships.get('military',0),
                ships=ships,**_research(_block(country,'tech_status',2)),
                **_settlements(country,index),**_economy(country))


def snapshot(save_path):
    """Return JSON-compatible rows keyed by country_id in the countries list."""
    info=inspect_save(save_path,expected_version='4.6.2')
    _require(info['player_count']==1 and info['ironman'] is False
             and info['multiplayer'] is not True,'single player')
    blob=Path(save_path).read_bytes()
    _require(hashlib.sha256(blob).hexdigest()==info['sha256'],'save changed')
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        text=archive.read('gamestate').decode('utf-8').replace('\r\n','\n')
    index={name:_records(_block(text,name,0),1)
           for name in ('country','fleet','colony','pop_jobs','districts','buildings')}
    return dict(date=info['date'],version=info['version'],sha256=info['sha256'],
                countries=[_empire(row,index) for row in _identities(text)])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('save',type=Path)
    print(json.dumps(snapshot(parser.parse_args().save),indent=2,allow_nan=False))
