"""Read a sealed monthly save panel once, then retain private numeric evidence."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
import re
from collections import Counter
from pathlib import Path
from zipfile import ZipFile
from . import archive24, jobs24, queues24, fleets24, ends18, runner, program
from .order_save16 import _block, _records, _num


def evidence(text, countries, employment):
    """Read actual destination flags, installed buildings and research queues."""
    from .invest25 import TARGETS
    from research.invest25 import BUILD
    labels={}
    if 'sst25_' in text:
        planets=_records(_block(_block(text,'planets',0),'planet',1),2)
        for pid,body in planets.items():
            if 'sst25_' in body:
                labels[pid]=re.findall(r'^\t{4}(sst25_\w+)=',body,re.M)
    buildings=_records(_block(text,'buildings',0),1)
    colonies=_records(_block(text,'colony',0),1)
    result={}
    for cid,record in employment.items():
        country=countries[cid]
        status=_block(country,'tech_status',2)
        active=re.findall(r'^\t{5}technology="(\w+)"$',status,re.M)
        completed=re.findall(r'^\t{3}technology="(\w+)"$',status,re.M)
        cards=re.findall(r'^\t{5}"(tech_\w+)"$',status,re.M)
        flags=re.findall(r'^\t{3}(sst25_\w+)=',country,re.M)
        result[cid]=dict(flags=flags,active=active,completed=sorted(set(completed)&TARGETS.keys()),
                         cards=sorted(set(cards)&TARGETS.keys()),science_levels=ends18._research(status)['tech_levels'],
                         empire_size=_num(country,'empire_size',2))
        for p in record['planets'] or []:
            colony=colonies[p['colony_id']]
            p['intent']=labels.get(p['planet_id'],[])
            if '\t\tbuildings_cache=\n' in colony:
                installed=Counter(ends18._kind(buildings[i]) for i in ends18._indices(colony,'buildings_cache'))
                p['sites']={key:installed[key] for key in BUILD.values()}
            else:
                p['sites']=None
    return result


def _one(item):
    path, digest, ids, date = item
    blob = path.read_bytes()
    if sha256(blob).hexdigest() != digest:
        raise ValueError('Changed snapshot '+date)
    with ZipFile(BytesIO(blob)) as save:
        text = save.read('gamestate').decode('utf8').replace('\r', '')
    employment = jobs24.read(text, ids)
    construction = queues24.read(text, ids)
    fleets = fleets24.read(text, ids)
    countries = _records(_block(text, 'country', 0), 1)
    investments=evidence(text,countries,employment)
    rows = {}
    for cid in ids:
        if fleets[cid]['date'] != date:
            raise ValueError('Wrong snapshot date '+date)
        ledger = ends18._economy(countries[cid])
        if ledger['budget_residuals']:
            raise ValueError('Budget imbalance '+date)
        rows[str(cid)] = dict(jobs=employment[cid], queues=construction[cid],
                              fleet=fleets[cid], stock=ledger['stock'], net=ledger['net'],
                              investment=investments[cid])
    return dict(date=date, digest=digest, rows=rows)


def extract(profile, output, workers=4):
    profile = runner.local(profile, directory=True)
    plan = json.loads((profile/'plan.json').read_bytes())
    ids = [x['country_id'] for x in plan['panel']]
    paths = list(archive24.files(profile,plan))
    index = json.loads((profile/'monthly/index.json').read_bytes())
    index['seed.sav'] = plan['params']['baseline']
    tasks = [(p, index[p.name], ids, program.date(i*30)) for i,p in enumerate(paths)]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        months = list(pool.map(_one,tasks))
    result = dict(months=months, run=plan['run_id'], controller=plan['params']['controller'],
                  plan_hash=runner.digest(profile/'plan.json'))
    with output.open('x',encoding='utf8') as f:
        json.dump(result,f,allow_nan=False,separators=(',',':'))
    return dict(arm=result['controller'], months=len(months), countries=len(ids),
                bytes=output.stat().st_size)


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('profile',type=Path)
    cli.add_argument('output',type=Path)
    cli.add_argument('--workers',type=int,default=4)
    print(extract(**vars(cli.parse_args())))
