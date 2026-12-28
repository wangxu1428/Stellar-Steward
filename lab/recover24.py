"""Diagnose a dropped resource row without editing logs or certifying a partial run."""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile
from . import archive24, ends18, observer, panel17, program, runner
from .order_save16 import _records, _block


def compare(lines, tag, date, ledger):
    """Only report same-date ledger values. No synthetic forecast receipts."""
    prefix = 'SSTROW|1|'+tag+'|pulse|'
    rows = [s.split(prefix,1)[1].strip() for s in lines if prefix in s]
    if rows.count('BEGIN|'+date) != 1:
        raise ValueError('Missing or repeated frame')
    start = rows.index('BEGIN|'+date)
    end = rows.index('END',start)
    fields = rows[start:end+1]
    keys = [row.split('|')[1] for row in fields if row.startswith('R|')]
    missing = set(observer.RESOURCES)-set(keys)
    if len(missing)!=1 or len(set(keys))!=len(keys) or ledger['budget_residuals']:
        raise ValueError('Not an isolated missing row')
    key = missing.pop()
    pos = list(observer.RESOURCES).index(key)+3
    if not all(key in ledger[k] for k in ('net','stock','income','expenses')):
        raise ValueError('No complete independent ledger')
    values = [ledger[k][key] for k in ('stock','net','income','expenses')]
    fields.insert(pos,'R|'+key+'|'+'|'.join(map(str,values)))
    text = '\n'.join('SSTOBS|1|'+tag+'|pulse|'+f for f in fields)
    frame, = observer.parse_log(text,tag)
    if frame['date']!=date or program.day(date)!=frame['days_passed']:
        raise ValueError('Misaligned calendar')
    differences = []
    for resource, entry in frame['resources'].items():
        if abs(entry['net']-ledger['net'].get(resource,0))>0.0001:
            raise ValueError('Net does not agree with save')
        if abs(entry['stock']-ledger['stock'].get(resource,0))>0.0001:
            differences.append(resource)
    return dict(date=date, missing=key, from_save=frame['resources'][key],
                other_stock_changes=differences, original_log_complete=False,
                eligible_for_live_trial=False)


def diagnose(profile,tag,date):
    plan = json.loads((profile/'plan.json').read_bytes())
    country = panel17.entries(plan['run_id'],plan['panel'])[tag]['country_id']
    name = 'autosave_'+date+'.sav'
    path = runner.local(profile/'save games/lab'/name)
    archive24.validate(path.read_bytes(), name)
    with ZipFile(path) as save:
        text = save.read('gamestate').decode('utf8').replace('\r','')
    countries = _records(_block(text,'country',0),1)
    ledger = ends18._economy(countries[country])
    log = runner.local(profile/'logs/game.log')
    return dict(**compare(log.read_text('utf8', errors='replace').splitlines(),tag,date,ledger),
                log_hash=runner.digest(log), save_hash=runner.digest(path), country_id=country)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('profile',type=Path)
    parser.add_argument('tag')
    parser.add_argument('date')
    print(json.dumps(diagnose(**vars(parser.parse_args())),allow_nan=False))
