"""Minimize previously recorded telemetry for offline arithmetic diagnostics."""
import argparse
from pathlib import Path
from decimal import Decimal
import json
import hashlib
from . import observer


def fixed(v):
    z=Decimal(str(v))*100000
    if z!=int(z):
        raise ValueError('more than five decimals')
    return int(z)


def extract(archive, profiles):
    reports=json.loads((archive/'matrix.json').read_bytes())
    ledgers=json.loads((archive/'ledger.json').read_bytes())['traces']
    traces=[]
    keys=sorted(observer.RESOURCES)
    for case,ledger in zip(reports,ledgers,strict=True):
        tag=case['tag']
        if tag!=ledger['tag'] or Path(tag).name!=tag or not tag.isalnum():
            raise ValueError('trace order')
        raw=(profiles/tag/'logs/game.log').read_bytes()
        if hashlib.sha256(raw).hexdigest()!=case['log_sha256'] or case['log_sha256']!=ledger['sources'][0]:
            raise ValueError('recording changed')
        frames=observer.parse_log(raw.decode('utf8'),tag)
        plan={(x['date'],x['resource']):[v for _,_,v in x['scheduled']] for x in ledger['rows']}
        history=[]
        for f,p in zip(frames,case['predictions'],strict=True):
            if f['date']!=p['date'] or (history and f['days_passed']-history[-1][0]!=30):
                raise ValueError('unmatched dates')
            def unit(k):
                v=f['resources'][k]
                return [fixed(v[name]) for name in ('stock','net','revenue','expenses')]+[
                    fixed(p['next_flow'][k]),plan.get((f['date'],k),[])]
            history.append((f['days_passed'],[unit(k) for k in keys]))
        traces.append([rows for _,rows in history])
    return dict(resources=keys,traces=traces)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('archive','profiles','out'):
        p.add_argument(name,type=Path)
    args=p.parse_args()
    data=extract(args.archive,args.profiles)
    with args.out.open('x',encoding='utf-8') as f:
        json.dump(data,f,separators=(',',':'))
