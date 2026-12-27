"""Exercise the batch transport on public, de-identified regression fixtures.

No game is launched. This deliberately uses a fresh local queue for historical
replays only and never connects to a production worker.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
import tempfile

if not __package__:sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lab.queueing import Queue
from lab.reconcile import replay_fixture


def run(root=None,workers=4):
    source=Path(__file__).with_name('regressions')/'4.6.2'
    jobs={p.stem:p for p in source.glob('*.json')}
    if len(jobs)!=8:raise ValueError('Expected the eight first-month witnesses')
    def validate(params):
        if set(params)!={'replay'} or params['replay'] not in jobs:
            raise ValueError('Unregistered replay witness')
    with tempfile.TemporaryDirectory(dir=root,prefix='case-replay-') as name:
        q=Queue(Path(name)/'queue',{'steady':validate})
        ids=[q.submit('steady',{'replay':k}) for k in sorted(jobs)]
        def take(n):
            total=0
            while True:
                lease=q.claim('reader'+str(n))
                if lease is None:return total
                key=lease.params['replay']
                r=replay_fixture(jobs[key])
                assert key==r['case_id'] and r['reproduced'] and r['metadata'][0]['kind']=='game'
                q.complete(lease,dict(replayed=True,kind='historical',resource=r['row']['resource'],
                                      error=r['row']['residual'],case=key))
                total+=1
        with ThreadPoolExecutor(max_workers=workers) as pool:
            loads=list(pool.map(take,range(workers)))
        rows=[q.result(k) for k in ids]
        assert all(r['replayed'] for r in rows) and sum(loads)==len({r['case'] for r in rows})==8
        assert all(q.status(k)['attempt']==1 for k in ids)
        seal=hashlib.sha256(json.dumps(rows,separators=(',',':'),sort_keys=True).encode()).hexdigest()
        return dict(jobs=len(rows),counts=loads,duplicates=0,output_sha256=seal,game_launches=0)


if __name__=='__main__':print(json.dumps(run()))
