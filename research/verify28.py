"""Check the selected L4 artifacts independently with NumPy on CPU."""
from pathlib import Path
import argparse
import json
from . import dynamic28 as d
from .trace28 import numpy_policy,observed,examine


def reproduce(fit,results,path,profiles=None):
    matched=0
    output=[]
    if [r['group'] for r in results]!=list(range(4)):
        raise ValueError('Missing group')
    for r in results:
        i=r['group']
        model=numpy_policy(path,i)
        for j,part in enumerate(('test','stress')):
            case=d.prepare(fit,8192,910700+i*1000+j,bool(j))
            for k,fn in [('ensemble',model),('forecast',d.forecast),('balance',d.balance)]:
                s=d.play(case,fn)[0]
                metrics=dict(wins=int(d.score(s).sum()),short=int((s.short>0).sum()),
                    science_miss=int((s.research<s.target).sum()),alloy_miss=int((s.alloy<s.reserve).sum()))
                if metrics!=r[part][k]:
                    raise ValueError((i,part,k,metrics,r[part][k]))
            matched+=8192
        if profiles:
            output.append(examine(profiles,fit,model))
    return dict(aggregate_cases=matched,trace=output)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('fit',type=Path)
    cli.add_argument('results',type=Path)
    cli.add_argument('weights',type=Path)
    cli.add_argument('--lab',nargs=2,type=Path)
    args=cli.parse_args()
    data=observed(*args.lab) if args.lab else None
    print(json.dumps(reproduce(json.loads(args.fit.read_text())['fit'],
        json.loads(args.results.read_text()),args.weights,data)))
