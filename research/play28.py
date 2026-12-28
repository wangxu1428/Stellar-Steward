"""Portable NumPy replay of the dynamic research prototype, no live game access."""
from pathlib import Path
import argparse
import json
import numpy as np
from . import dynamic28 as d
from .trace28 import forecast,numpy_policy


def replay(case,policy):
    final,history=d.play(case,policy,True)
    result=dict(n=len(final.alloy),wins=int(d.score(final).sum()),short=int((final.short>0).sum()))
    if len(final.alloy)==1:
        trace=[]
        for v,a in history:
            trace.append(dict(month=240-v.left,alloys=int(v.alloy[0]),science=int(v.research[0]),
                war=int(v.war[0]),offer=int(v.cards[0]),tool='ABCD'[int(a[0])],
                selected=int(d.pick(v,a)[0])))
        result.update(trace=trace,alloy=int(final.alloy[0]),reserve=int(final.reserve[0]),
                      science=int(final.research[0]),target=int(final.target[0]))
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('fit',type=Path)
    cli.add_argument('weights',type=Path)
    cli.add_argument('--seed',type=int,default=811001)
    cli.add_argument('--count',type=int,default=1)
    cli.add_argument('--index',type=int,help='Inspect this row of the original batch')
    cli.add_argument('--stress',action='store_true')
    cli.add_argument('--group',type=int,choices=range(4))
    args=cli.parse_args()
    if not 1<=args.count<=100000:
        cli.error('Expected between one and 100000 simulations')
    case=d.prepare(json.loads(args.fit.read_text())['fit'],args.count,args.seed,args.stress)
    if args.index is not None:
        if not 0<=args.index<args.count:
            cli.error('Index outside batch')
        s,t,times=case
        cut=slice(args.index,args.index+1)
        case=(d.State(*(x[cut] for x in s)),d.Tape(t.menus[:,cut],t.onset[cut],
              t.duration[cut],t.demand[cut]),times)
    print(json.dumps({k:replay(case,policy) for k,policy in
         [('balance',d.balance),('forecast',forecast),('ensemble',numpy_policy(args.weights,args.group))]}))
