"""One-token decisions for the moving horizon, with verified failure replay."""
import argparse
import json
from pathlib import Path
import numpy as np
import torch
import torch.nn.functional as F
from safetensors.torch import save_file
if __package__:
    from . import dynamic28 as d
    from .train28 import compare
    from .language27 import capture,open_model,LastLayer,now
    from .deploy27 import load
else:
    import dynamic28 as d
    from train28 import compare
    from language27 import capture,open_model,LastLayer,now
    from deploy27 import load

PREFIX=('Meet alloy and research quotas without deficit. A lab science B forge science '
        'C lab economy D forge economy. ')


def prompts(v):
    a,r=d.gaps(v)
    base=d.balance(v)
    return [f'{v.left}mo A{stock} production {flow} war {w} age {age} '
            f'need A{x} R{y} cards {c:05b} owned {l:05b} '
            f'gap {"industry" if b else "science"} choose'
            for stock,flow,w,age,x,y,c,l,b in zip(v.alloy,v.forge,v.war,v.age,a,r,v.cards,v.learned,base)]


def encode(model,tok,rows):
    return capture(model,tok,rows,render=str,prefix=PREFIX)


def policy(model,tok):
    def act(v):
        (_,_,z),_=encode(model,tok,prompts(v))
        return z[:,:4].argmax(1).cpu().numpy()
    return act


def examples(case,act,limit,seed,failures):
    s,h=d.play(case,act,True)
    ids=np.flatnonzero(~d.score(s)) if failures else np.arange(len(s.alloy))
    rows=[]
    for i,(v,a) in enumerate(h):
        q=d.counterfactual(case,h,i,ids)
        visible=prompts(v)
        keep=np.ptp(q,axis=1)>.01
        if failures:
            keep&=q.max(1)>d.value(s)[ids]+.02
        for k in np.flatnonzero(keep):
            rows.append((visible[ids[k]],q[k],int(d.balance(v)[ids[k]])))
    rng=np.random.default_rng(seed)
    if len(rows)>limit:
        rows=[rows[i] for i in rng.choice(len(rows),limit,replace=False)]
    text,y,b=zip(*rows)
    return (list(text),np.array(y,dtype='f'),np.array(b)),dict(
        episodes=len(s.alloy),success=int(d.score(s).sum()),examples=len(rows),
        recoverable=int((np.max(y,axis=1)>0).sum()))


def fit_epoch(layer,bank,steps,imitate):
    x,h,q,teacher=bank
    opt=torch.optim.AdamW(layer.parameters(),lr=.001,fused=True)
    start=now()
    for j in range(steps):
        idx=torch.randint(len(x),(256,),device='cuda')
        z=layer(x[idx],h[idx])[:,:4]
        lp=z.log_softmax(1)
        y=q[idx]
        a=y-y.mean(1,keepdim=True)
        if j<imitate:
            loss=F.cross_entropy(z,teacher[idx])
        else:
            loss=-((lp.exp()*a).sum(1)+.25*(lp*(y/.12).softmax(1)).sum(1)).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(layer.parameters(),1.)
        opt.step()
    return steps*256/(now()-start)


def study(path,fit,out):
    torch.manual_seed(287110)
    out.mkdir(exist_ok=False)
    tok,base=open_model(path)
    layer=LastLayer(base).cuda()
    result=[]
    bank=None
    for j in range(2):
        if j==0:
            act=d.balance
        else:
            _,first=load(path,out/'first.safetensors')
            act=policy(first,tok)
        case=d.prepare(fit,768 if not j else 512,287110+j)
        (rows,q,b),stats=examples(case,act,4096 if not j else 2048,290+j,j==1)
        (x,h,_),stats['capture']=encode(base,tok,rows)
        new=(x,h,torch.from_numpy(q).cuda(),torch.from_numpy(b).cuda())
        bank=new if bank is None else tuple(torch.cat([a,b]) for a,b in zip(bank,new))
        stats['samples_s']=fit_epoch(layer,bank,480 if not j else 300,120 if not j else 0)
        result.append(stats)
        save_file(layer.state_dict(),str(out/('first.safetensors' if not j else 'replay.safetensors')))
    return dict(training=result,peak_mib=torch.cuda.max_memory_allocated()/2**20)


def evaluate(path,fit,out,n=192):
    tok,first=load(path,out/'first.safetensors')
    _,replay=load(path,out/'replay.safetensors')
    policies=dict(balance=d.balance,before=policy(first,tok),replay=policy(replay,tok))
    results=[]
    for seed in (450111,450121,450131):
        row=dict(seed=seed)
        for hard in (False,True):
            row['stress' if hard else 'test']=compare(d.prepare(fit,n,seed+int(hard),hard),policies)
        results.append(row)
    return results


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('mode',choices=['train','eval'])
    for name in ('weights','fit','out'):
        cli.add_argument(name,type=Path)
    args=cli.parse_args()
    func=study if args.mode=='train' else evaluate
    print(json.dumps(func(args.weights,json.loads(args.fit.read_text())['fit'],args.out),allow_nan=False))
