"""Select on both validation regimes, freeze, then test on untouched paired seeds."""
import argparse
import json
import copy
from pathlib import Path
import numpy as np
import torch
from safetensors.torch import save_file,load_file
if __package__:
    from . import dynamic28 as d
    from .train28 import net,collect,update,choose
    from .confirm28 import consensus,evaluate,forecast
else:
    import dynamic28 as d
    from train28 import net,collect,update,choose
    from confirm28 import consensus,evaluate,forecast


def snapshots(fit,seed):
    torch.manual_seed(seed)
    m=net()
    data,_=collect(d.prepare(fit,6144,seed),d.balance,False)
    update(m,data,160,True)
    update(m,data,650)
    states=[copy.deepcopy(m).eval()]
    for j in range(2):
        case=d.prepare(fit,4096,seed+10+j,hard=bool(j))
        extra,_=collect(case,choose(m),True)
        data=tuple(np.concatenate((a,b)) for a,b in zip(data,extra))
        update(m,data,400)
        states.append(copy.deepcopy(m).eval())
    return states


def validate(cases,act):
    return np.array([d.score(d.play(c,act)[0]).sum() for c in cases],dtype=int)


def trial(fit,group,out):
    root=910000+group*1000
    runs=[snapshots(fit,root+i*100) for i in range(3)]
    validation=[d.prepare(fit,4096,root+500+i,bool(i)) for i in range(2)]
    base=validate(validation,forecast)
    # Rank by worst normalized improvement across the two validation distributions.
    def merit(values):
        return min((values-base)/np.maximum(base,1))
    scores=np.array([[validate(validation,choose(m)) for m in run] for run in runs])
    selected=[max(range(3),key=lambda i:merit(row[i])) for row in scores]
    candidates=[run[i] for run,i in zip(runs,selected)]
    pool=[[],*[ [m] for m in candidates ],candidates]
    values=[base]+[validate(validation,consensus(ms)) for ms in pool[1:]]
    index=max(range(len(pool)),key=lambda i:merit(values[i]))
    frozen=[]
    for k,m in enumerate(pool[index]):
        f=out/f'g{group}-{k}.safetensors'
        save_file(m.state_dict(),str(f))
        copy_net=net()
        copy_net.load_state_dict(load_file(str(f)))
        frozen.append(copy_net.eval())
    act=consensus(frozen) if frozen else forecast
    row=dict(group=group,checkpoints=selected,choice=index,models=len(frozen),
             validation=np.array(values).tolist(),epochs=scores.tolist())
    for i,part in enumerate(['test','stress']):
        row[part]=evaluate(d.prepare(fit,8192,root+700+i,bool(i)),act)
    return row


def study(fit,out):
    out.mkdir(exist_ok=False)
    return [trial(fit,k,out) for k in range(4)]


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('fit',type=Path)
    cli.add_argument('out',type=Path)
    args=cli.parse_args()
    print(json.dumps(study(json.loads(args.fit.read_text())['fit'],args.out)))
