"""Locked confirmation splits. One action per observation. No future rollout at test."""
import argparse
import json
from pathlib import Path
import numpy as np
import torch
from safetensors.torch import load_file
if __package__:
    from . import dynamic28 as d
    from .train28 import net,paired
else:
    import dynamic28 as d
    from train28 import net,paired


def forecast(v):
    # Give the more productive science cards priority until research is covered.
    a,r=d.gaps(v)
    need=a+v.war*np.minimum(v.left,np.maximum(5,35-v.age))
    return (4*need>3*r).astype(np.int64)+2*(r<=0)


def consensus(models):
    @torch.no_grad()
    def policy(v):
        x=torch.from_numpy(d.features(v)).cuda()
        p=torch.stack([m(x).softmax(1) for m in models])
        return p.mean(0).argmax(1).cpu().numpy()
    return policy


def summarize(s):
    return dict(wins=int(d.score(s).sum()),short=int((s.short>0).sum()),
                alloy_miss=int((s.alloy<s.reserve).sum()),science_miss=int((s.research<s.target).sum()))


def evaluate(case,act):
    policies=dict(balance=d.balance,forecast=forecast,ensemble=act)
    rows={name:d.play(case,p)[0] for name,p in policies.items()}
    result={k:summarize(v) for k,v in rows.items()}
    a=d.score(rows['ensemble'])
    result['paired']={k:paired(a,d.score(rows[k])) for k in ('balance','forecast')}
    return result


def run(fit,checkpoints,n=4096):
    models=[]
    for seed in (28001,28201,28401):
        m=net()
        m.load_state_dict(load_file(str(checkpoints/f'policy-{seed}.safetensors')))
        models.append(m.eval())
    policy=consensus(models)
    return {k:[evaluate(d.prepare(fit,n,811001+10*i+int(hard),hard),policy)
            for i in range(8)] for k,hard in [('test',False),('stress',True)]}


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('fit',type=Path)
    cli.add_argument('checkpoints',type=Path)
    args=cli.parse_args()
    print(json.dumps(run(json.loads(args.fit.read_text())['fit'],args.checkpoints)))
