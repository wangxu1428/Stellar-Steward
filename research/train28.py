"""Counterfactual policy improvement and frozen paired evaluation on a single GPU."""
import argparse
from pathlib import Path
import json
import time
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
from safetensors.torch import save_file,load_file
if __package__:
    from . import dynamic28 as d
else:
    import dynamic28 as d


def net():
    return nn.Sequential(nn.Linear(23,96),nn.SiLU(),nn.Linear(96,96),nn.SiLU(),nn.Linear(96,4)).cuda()


def choose(model):
    @torch.no_grad()
    def policy(v):
        return model(torch.from_numpy(d.features(v)).cuda()).argmax(1).cpu().numpy()
    return policy


def collect(case,policy,replay,*,utility=None):
    s,h=d.play(case,policy,True)
    strict=utility is None  # Keep the original three-condition benchmark reproducible.
    ids=np.flatnonzero(~d.score(s)) if replay and strict else np.arange(len(s.alloy))
    blocks=[]
    improved=0
    for i,(v,a) in enumerate(h):
        y=d.counterfactual(case,h,i,ids,utility=d.value if strict else utility)
        keep=np.ptp(y,axis=1)>1e-5
        gain=y.max(1)-y[np.arange(len(ids)),a[ids]]
        improved+=int((gain>1e-5).sum())
        if replay:
            if strict:
                keep&=y.max(1)>d.value(s)[ids]+.02
            else:
                # Both branches use the same continuation after the decision.
                keep&=gain>1e-5
        blocks.append((d.features(v)[ids][keep],y[keep],d.balance(v)[ids][keep]))
    x,y,teacher=[np.concatenate(cols) for cols in zip(*blocks)]
    if not strict:
        return (x,y.astype('f'),teacher),dict(states=len(x),episodes=len(s.alloy),
                    improvable_rows=improved,mean_utility=float(utility(s).mean()))
    return (x,y.astype('f'),teacher),dict(states=len(x),episodes=len(s.alloy),
         failed=int((~d.score(s)).sum()),recoverable_rows=int((y.max(1)>0).sum()))


def update(model,data,steps,imitate=False):
    x,y,teacher=[torch.as_tensor(a,device='cuda') for a in data]
    optim=torch.optim.AdamW(model.parameters(),lr=.003,fused=True)
    torch.cuda.synchronize()
    start=time.perf_counter()
    for _ in range(steps):
        idx=torch.randint(len(x),(512,),device='cuda')
        logits=model(x[idx])
        if imitate:
            loss=F.cross_entropy(logits,teacher[idx])
        else:
            q=y[idx]
            advantage=q-q.mean(1,keepdim=True)
            lp=logits.log_softmax(1)
            loss=-((lp.exp()*advantage).sum(1)+.3*(lp*F.softmax(q/.12,1)).sum(1)).mean()
        optim.zero_grad(set_to_none=True)
        loss.backward()
        optim.step()
    torch.cuda.synchronize()
    return round(steps*512/(time.perf_counter()-start))


def paired(a,b):
    return dict(n=len(a),wins=int(a.sum()),base=int(b.sum()),only=int((a&~b).sum()),
                lost=int((~a&b).sum()))


def compare(case,policies):
    base=d.score(d.play(case,d.balance)[0])
    result={}
    for name,policy in policies.items():
        start=time.perf_counter()
        s,h=d.play(case,policy,True)
        sec=time.perf_counter()-start
        actions=np.stack([a for _,a in h])
        result[name]=dict(**paired(d.score(s),base),seconds=sec,short=int((s.short>0).sum()),
           switches=int((actions[1:]!=actions[:-1]).sum()),orders=np.bincount(actions.ravel(),minlength=4).tolist())
    return result


def run(fit,seed,out):
    torch.manual_seed(seed)
    model=net()
    data,first=collect(d.prepare(fit,6144,seed),d.balance,False)
    im=update(model,data,160,True)
    speed=update(model,data,650)
    before=net()
    before.load_state_dict(model.state_dict())
    failures=[]
    for j in range(2):
        case=d.prepare(fit,4096,seed+10+j,hard=bool(j))
        extra,info=collect(case,choose(model),True)
        data=tuple(np.concatenate((a,b)) for a,b in zip(data,extra))
        info['samples_s']=update(model,data,400)
        failures.append(info)
    file=out/f'policy-{seed}.safetensors'
    save_file(model.state_dict(),str(file))
    frozen=net()
    frozen.load_state_dict(load_file(str(file)))
    if not all(torch.equal(x,y) for x,y in zip(frozen.parameters(),model.parameters())):
        raise ValueError('Reload changed weights')
    policies=dict(reactive=d.reactive,balance=d.balance,before=choose(before),replay=choose(frozen))
    result=dict(seed=seed,first=first,replay=failures,imitation_s=im,updates_s=speed)
    for hard in (False,True):
        case=d.prepare(fit,4096,seed+70000+int(hard),hard)
        result['stress' if hard else 'test']=compare(case,policies)
    return result


def study(fit,out):
    out.mkdir(exist_ok=False)
    start=time.perf_counter()
    rows=[run(fit,k,out) for k in (28001,28201,28401)]
    return dict(device=torch.cuda.get_device_name(),trials=rows,seconds=time.perf_counter()-start)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('fit',type=Path)
    cli.add_argument('out',type=Path)
    args=cli.parse_args()
    print(json.dumps(study(json.loads(args.fit.read_text())['fit'],args.out),allow_nan=False))
