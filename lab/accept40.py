"""Assemble scoped, reproducible evidence. No training or live game access."""
import argparse
from contextlib import closing
import csv
import hashlib
import json
from pathlib import Path
import sqlite3

from . import holdout40, review30, window36
from research import atlas40


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def gpu_check(data):
    if 'A100' not in data['device']:
        raise ValueError('different device')
    for name in ('dynamic28.py','oracle40.py'):
        if sha(Path(atlas40.__file__).with_name(name))!=data['sha256'][name]:
            raise ValueError('stale CUDA receipt')
    rows=data['results']
    expected={(g,bool(h),407000+10*i+h) for i,g in enumerate((6,22,21,1,5,11,12,13,60))
              for h in range(2)}
    if len(rows)!=len(expected) or {(r['gap'],r['stress'],r['seed']) for r in rows}!=expected:
        raise ValueError('missing GPU arm')
    for r in rows:
        if (r['runs']!=4096 or r['months']!=240*r['runs'] or
                r['checks']!=5*r['runs']*len(range(0,240,r['gap'])) or
                r['max_error']!=0 or r['mismatches']!=0):
            raise ValueError('GPU disagreement or incomplete run')
    return {k:sum(r[k] for r in rows) for k in ('runs','months','checks','mismatches')}


def inventory(db,game,output):
    version,manifest=db.execute('select * from run').fetchone()
    if version!=json.loads((game/'launcher-settings.json').read_text('utf-8-sig'))['version']:
        raise ValueError('runtime changed')
    digest=hashlib.sha256()
    catalog={k:(v,h) for k,v,h in db.execute('select path,kind,sha256 from files')}
    for p,kind in atlas40.sources(game):
        key=p.relative_to(game).as_posix()
        h=sha(p)
        if catalog.pop(key,None)!=(kind,h):
            raise ValueError('stale file: '+key)
        digest.update((key+'\0'+h+'\n').encode())
    if catalog or manifest!=digest.hexdigest() or db.execute('select count(*) from issue').fetchone()[0]:
        raise ValueError('partial or stale manifest')
    counts=dict(db.execute('select kind,count(distinct name) from symbol group by kind'))
    with (output/'references.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['文件','行','类别','目标','形式','静态状态','已匹配的调用实例'])
        w.writerows(db.execute("""SELECT f.path,a.line,l.kind,target,form,l.status,
             (SELECT count(*) FROM bound b WHERE b.fid=l.fid AND b.n=l.n AND b.status='unique')
             FROM link l JOIN files f ON f.fid=l.fid JOIN node a ON a.fid=l.fid AND a.n=l.n
             WHERE l.status!='unique' ORDER BY l.status,f.path,a.line"""))
    return dict(game=version,manifest=manifest,definitions=counts,
                links=dict(db.execute('SELECT status,count(*) FROM link GROUP BY status')),
                bindings=dict(db.execute('SELECT status,count(*) FROM bound GROUP BY status')))


def job_estimate(out,profiles,first,second):
    plan=out/'plan.json'
    data=json.loads(plan.read_bytes())
    if data!=holdout40.predict(window36.compare(profiles/'win36a',profiles/'win36b'),data['gap']):
        raise ValueError('forecast differs from calibration')
    observed=window36.compare(profiles/first,profiles/second)
    result=holdout40.evaluate(data,observed)
    receipt=json.loads((out/'settled.json').read_bytes())
    if receipt['plan_sha']!=sha(plan) or receipt['data']!=result:
        raise ValueError('mismatched real game receipt')
    rows=[]
    for i,key in enumerate(window36.METRICS):
        truth=observed['net_during'][i]
        rows.append(dict(metric=key,proxy=data['proxy'][i],forecast=data['scaled'][i],
                         observed=truth,error=data['scaled'][i]-truth))
    return dict(build=observed['spec']['build'],seed=observed['spec']['seed'],
                gap=data['gap'],flows=rows,stock_residual=result['stock_minus_flow'])


def main():
    cli=argparse.ArgumentParser()
    for name in ('out','game','profiles','database'):
        cli.add_argument(name,type=Path)
    cli.add_argument('first')
    cli.add_argument('second')
    a=cli.parse_args()
    with closing(sqlite3.connect(a.database.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        rules=inventory(db,a.game,a.out)
    cuda=gpu_check(json.loads((a.out/'oracle.json').read_bytes()))
    pair=job_estimate(a.out,a.profiles,a.first,a.second)
    profiles=[a.profiles/('def30'+x) for x in 'abcd']
    for p in profiles:
        meta=json.loads((p/'probe29.json').read_bytes())
        if (meta['build'],meta['source'])!=(pair['build'],pair['seed']):
            raise ValueError('incompatible scope')
    prior=review30.verify(a.game,profiles)['resources']
    result=dict(index=rules,synthetic_ledger=cuda,job_pair=pair,
                deficit_options=[k for k,v in prior.items() if 'approach' in v],
                static_shortages={k:v['matched'] for k,v in prior.items() if 'matched' in v},
                scope='local script index, synthetic accounting, matched job order and selected shortage effects',
                real_campaign_verified=False,
                open_questions=['normal construction and assignment','empire and DLC transfer',
                                'market fills and price impact','real draws and war outcomes'])
    print(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2))


if __name__=='__main__':
    main()
