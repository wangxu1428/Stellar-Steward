"""Read the existing collector's public metrics. No cloud commands or gameplay effects."""
import argparse
import json
import math
from pathlib import Path
import time


def evaluate(history):
    rounds=[]
    details=[]
    used=set()
    for row in history:
        if 'blind' not in row:
            continue
        rec={}
        idx=row['index']
        if rounds and idx<=rounds[-1]['round']:
            raise ValueError('Checkpoints out of order')
        for offset,key in enumerate(['fit','test']):
            item=row['blind'][key]
            seed=item['seed']
            if seed in used or seed!=94000000+2*idx+offset or item['hard']!=bool(offset):
                raise ValueError('Invalid holdout identity')
            used.add(seed)
            x=item['trained']
            n=x['model']['n']
            a=x['model']['success']
            base=item['base']['success']
            if (n!=192 or item['base']['n']!=n or a-base!=item['gains']-item['losses']
                    or any(m['n']!=n for m in x['rules'].values())
                    or set(x['rules'])!={'forecast','reactive','balance'}):
                raise ValueError('Not matched')
            b=max(m['success'] for m in x['rules'].values())
            if not all(type(k) is int and 0<=k<=n for k in [a,b,base,item['unique']]):
                raise ValueError('Invalid counts')
            rec[key]=dict(n=n,base=base,agent=a,strongest_rule=b,unique=item['unique'],lead=a-b)
        rounds.append(dict(round=idx,**rec))
    # Disjoint, prespecified three-checkpoint windows. Hoeffding for paired
    # differences in [-1,1]; alpha spending across windows and both domains.
    for k in range(1,len(rounds)//3+1):
        window=rounds[3*k-3:3*k]
        cert={}
        for key in ['fit','test']:
            n=sum(x[key]['n'] for x in window)
            gains=[x[key]['lead'] for x in window]
            low=sum(gains)/n-math.sqrt(2*math.log(2*k*(k+1)/.05)/n)
            cert[key]=dict(lower_bound=low,positive_every_round=min(gains)>0,
                           passes=min(gains)>0 and low>0)
        details.append(dict(end=window[-1]['round'],**cert))
    return dict(batches=rounds,windows=details,first_signal=next(
        (v['end'] for v in details if v['fit']['passes'] and v['test']['passes']),None),
        scope='screening only; confirm a frozen checkpoint on fresh seeds',
        l2_candidates=[],native_verified=False)


def main(root):
    root=Path(root)
    end=json.loads((root/'window.json').read_bytes())['deadline']+1200
    destination=root/'rule-watch.json'
    previous=None
    while True:
        buf=(root/'history.jsonl').read_bytes()
        if buf!=previous:
            data=evaluate([json.loads(x) for x in buf.splitlines()])
            tmp=destination.with_suffix('.writing')
            tmp.write_text(json.dumps(data,indent=2,allow_nan=False))
            tmp.replace(destination)
            previous=buf
        if time.time()>=end or (root/'STOP').exists():
            break
        time.sleep(75)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root')
    main(parser.parse_args().root)
