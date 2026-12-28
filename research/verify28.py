"""Check the selected L4 artifacts independently with NumPy on CPU."""
from pathlib import Path
import argparse
import json
from . import dynamic28 as d
from .trace28 import numpy_policy,observed,examine


def reproduce(fit,results,path,profiles=None):
    matched=0
    output=[]
    counterexamples=[]
    if [r['group'] for r in results]!=list(range(4)):
        raise ValueError('Missing group')
    for r in results:
        i=r['group']
        model=numpy_policy(path,i)
        for j,part in enumerate(('test','stress')):
            case=d.prepare(fit,8192,910700+i*1000+j,bool(j))
            wins={}
            traces={}
            for k,fn in [('ensemble',model),('forecast',d.forecast),('balance',d.balance)]:
                s,traces[k]=d.play(case,fn,True)
                wins[k]=d.score(s)
                metrics=dict(wins=int(d.score(s).sum()),short=int((s.short>0).sum()),
                    science_miss=int((s.research<s.target).sum()),alloy_miss=int((s.alloy<s.reserve).sum()))
                if metrics!=r[part][k]:
                    raise ValueError((i,part,k,metrics,r[part][k]))
            losses=wins['forecast']&~wins['ensemble']
            rescues=wins['ensemble']&~wins['forecast']
            pair=r[part]['paired']['forecast']
            if int(losses.sum())!=pair['lost'] or int(rescues.sum())!=pair['only']:
                raise ValueError('Paired outcome mismatch')
            for idx in losses.nonzero()[0]:
                orders={k:''.join('ABCD'[a[idx]] for _,a in traces[k]) for k in ('forecast','ensemble')}
                counterexamples.append(dict(group=i,stress=bool(j),seed=910700+i*1000+j,
                    batch_size=8192,index=int(idx),orders=orders))
            matched+=8192
        if profiles:
            output.append(examine(profiles,fit,model))
    return dict(aggregate_cases=matched,trace=output,counterexamples=counterexamples)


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
