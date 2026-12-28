"""Read a sealed monthly save panel once, then retain private numeric evidence."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile
from . import archive24, jobs24, queues24, fleets24, ends18, runner, program
from .order_save16 import _block, _records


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
    rows = {}
    for cid in ids:
        if fleets[cid]['date'] != date:
            raise ValueError('Wrong snapshot date '+date)
        ledger = ends18._economy(countries[cid])
        if ledger['budget_residuals']:
            raise ValueError('Budget imbalance '+date)
        rows[str(cid)] = dict(jobs=employment[cid], queues=construction[cid],
                              fleet=fleets[cid], stock=ledger['stock'], net=ledger['net'])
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
