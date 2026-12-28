"""Frozen CPU comparator from retry27. No training data or model required."""
import argparse
import json
from pathlib import Path

from . import text27 as ref


def play(state):
    if not isinstance(state,(list,tuple)) or len(state)!=16 or not all(
            type(i) is int and 0<=i<=1000000 for i in state) or state[5]>255:
        raise ValueError('Expected 16 bounded integers and eight vacancy bits')
    attempts=[]
    order=0
    for _ in range(2):
        a,r,miss,spent=ref.execute(state,order)
        da,dr=max(0,state[-1]-a),max(0,state[-2]-r)
        ok=not (miss or da or dr)
        attempts.append(dict(operator=ref.NAMES[order],alloys=a,science=r,short=miss,
                             investment=spent,verified=ok,penalty=da+dr+100*miss))
        if ok:
            break
        # Best on training recoveries for a science-only gap is E. Otherwise B.
        order=4 if dr and not da and not miss else 1
    return dict(state=state,attempts=attempts,submitted=min(attempts,key=lambda a:a['penalty']))


def benchmark():
    result={}
    for hard in (False,True):
        cases=[play(ref.state(30111+int(hard)*5000+i,hard=hard)) for i in range(2048)]
        result['shift' if hard else 'test']=dict(n=len(cases),
            first=sum(c['attempts'][0]['verified'] for c in cases),
            rule=sum(c['submitted']['verified'] for c in cases),
            calls=sum(len(c['attempts']) for c in cases))
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--benchmark',action='store_true')
    cli.add_argument('--state',type=Path)
    cli.add_argument('--seed',type=int,default=18071)
    cli.add_argument('--hard',action='store_true')
    args=cli.parse_args()
    if args.benchmark:
        print(json.dumps(benchmark()))
    else:
        x=json.loads(args.state.read_text()) if args.state else ref.state(args.seed,hard=args.hard)
        print(json.dumps(play(x)))
