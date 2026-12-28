"""Bounded, reproducible differential batches. No game, credentials or save data."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import sys
import time

NAMES = ('industry14', 'pressure14', 'ledger14')
WIDTH = (24, 37, 26)


def case(index, count):
    if type(index) is not int or not 0 <= index < 1000000:
        raise ValueError('bad batch')
    if type(count) is not int or not 64 <= count <= 65536:
        raise ValueError('bad batch size')
    return dict(index=index, model=NAMES[index % 3], count=count, seed=462001 + index)


def validate(row, index, count):
    want = case(index, count)
    if not isinstance(row, dict) or any(type(row.get(k)) is not type(v) or row[k] != v for k,v in want.items()):
        raise ValueError('wrong case')
    if row.get('device') not in ('NVIDIA L4', 'CUDA: NVIDIA L4'):
        raise ValueError('unverified L4')
    if type(row.get('errors')) is not int or row['errors'] != 0:
        raise ValueError('numeric discrepancy')
    if type(row.get('compared_fields')) is not int or row['compared_fields'] != count * WIDTH[index % 3]:
        raise ValueError('partial comparison')


def exercise(index, count, gpu=True):
    import importlib
    spec = case(index, count)
    module = importlib.import_module((__package__+'.' if __package__ else '')+spec['model'])
    seed = spec['seed']
    options = dict(gpu=gpu)
    if index % 3 == 1:
        # Pressure uses its module-level SEED. Restore it after each standalone test.
        old = module.SEED
        module.SEED = seed
    else:
        options['seed'] = seed
    if index % 3 == 0:
        rng = random.Random(seed)
        s = module.example(months=rng.choice((24,36,60,90,120)))
        s.update(queue_days=rng.choice((0,1,29,30,59,60,90,120)),
                 travel_days=rng.choice((0,30,60,90,120)),
                 slots=rng.choice((1,2,3,6,12)), cap_room=rng.randrange(1,64),
                 idle_pops=rng.choice((99,100,199,200,450,600)),
                 build_slots=rng.choice((1,2,3)))
        s['science_target']=[47000*s['months']]*3
        options['scenario'] = s
    try:
        result = module.run(count, **options)
    finally:
        if index % 3 == 1:
            module.SEED = old
    row = {k:result[k] for k in ('device','count','seed','errors','compared_fields','seconds')}
    row.update(index=index,model=spec['model'])
    if 'scenario' in options:
        row['assumptions'] = options['scenario']
    if gpu:
        validate(row, index, count)
    return row


def sources(root):
    return {k+'.py':(root/(k+'.py')).read_bytes() for k in (*NAMES,'sweep14')}


def revision(files):
    return hashlib.sha256(b''.join(k.encode()+b'\0'+hashlib.sha256(v).digest()
                                   for k,v in sorted(files.items()))).hexdigest()


def worker(folder, begin, end, count, digest):
    if not 0 <= begin < end <= 300 or revision(sources(folder)) != digest:
        raise ValueError('different program or empty shard')
    for i in range(begin,end):
        if (folder/'stop').exists():
            break
        row = exercise(i,count)
        row['revision'] = digest
        tmp = folder/f'{i}.part'
        tmp.write_text(json.dumps(row,allow_nan=False),'utf8')
        tmp.replace(folder/f'{i}.json')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('begin',type=int)
    p.add_argument('end',type=int)
    p.add_argument('count',type=int)
    p.add_argument('digest')
    a=p.parse_args()
    worker(Path(__file__).resolve().parent, a.begin,a.end,a.count,a.digest)
