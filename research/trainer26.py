"""GPU training with exact returns for the finite four-stage policy class.

No private weights or examples. Reports contain only aggregate metrics.
"""
import copy
import time
import json
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
if __package__:
    from . import arena26 as arena
else:
    import arena26 as arena


class Policy(nn.Module):
    def __init__(self):
        super().__init__()
        self.trunk=nn.Sequential(nn.Linear(24,128),nn.SiLU(),nn.Linear(128,128),nn.SiLU())
        self.head=nn.Linear(128,256)
        self.adapter=None

    def adapt(self):
        self.requires_grad_(False)
        self.adapter=nn.Sequential(nn.Linear(128,16,bias=False),nn.Linear(16,256,bias=False)).to('cuda')
        nn.init.zeros_(self.adapter[-1].weight)

    def forward(self,x):
        h=self.trunk(x)
        y=self.head(h)
        return y if self.adapter is None else y+self.adapter(h)


def sync():
    torch.cuda.synchronize()
    return time.perf_counter()


def dataset(engine,n,seed,hard=False):
    task=arena.scenarios(n,seed,hard)
    x=torch.as_tensor(arena.features(task),device='cuda')
    y=torch.as_tensor(arena.teacher(task),device='cuda')
    start=sync()
    scores=engine.scores(task)
    engine.cp.cuda.get_current_stream().synchronize()
    table=torch.from_dlpack(scores)
    return x,y,table,n*256/(sync()-start)


def fit(model,train,stage,steps,anchor=None,batch=1024):
    x,target,table,_=train
    params=[p for p in model.parameters() if p.requires_grad]
    opt=torch.optim.AdamW(params,lr=.003 if model.adapter is None else .009,fused=True)
    rng=torch.Generator(device='cuda').manual_seed(717)
    start=sync()
    for _ in range(steps):
        idx=torch.randint(len(x),(batch,),device='cuda',generator=rng)
        logits=model(x[idx])
        if stage=='expert':
            loss=F.cross_entropy(logits,target[idx])
        else:
            value=table[2,idx]
            logp=F.log_softmax(logits,dim=1)
            # Exact expected return, with detached per-state centering.
            advantage=value-value.mean(1,keepdim=True)
            objective=-(logp.exp()*advantage).sum(1).mean()
            if stage=='rl':
                loss=objective
            else:
                # Distill a soft distribution over good trajectories, including ties.
                q=F.softmax(value/.10,dim=1)
                loss=objective-.45*(q*logp).sum(1).mean()
                if anchor is not None:
                    loss=loss+.015*F.kl_div(logp,anchor[idx],reduction='batchmean')
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params,1.,foreach=True)
        opt.step()
    elapsed=sync()-start
    return dict(seconds=elapsed,examples_s=round(batch*steps/elapsed),
                parameters=sum(p.numel() for p in params),updates=steps,loss=float(loss.detach()))


def measure(table,chosen):
    ok,cost,score=table
    rows=torch.arange(len(chosen),device='cuda')
    won=ok[rows,chosen].bool()
    possible=ok.amax(1)>0
    n=int(won.sum())
    return dict(n=len(chosen),success=n,rate=n/len(chosen),solvable=int(possible.sum()),
        conditional=n/max(1,int(possible.sum())),reward=float(score[rows,chosen].mean()),
        capital=float(cost[rows,chosen][won].mean()) if n else None)


@torch.no_grad()
def evaluate(models,data,seed):
    x,y,table,_=data
    result={}
    picks={'heuristic':y,'default':torch.zeros_like(y),'oracle':table[2].argmax(1)}
    g=torch.Generator(device='cuda').manual_seed(seed)
    # A random search without replacement, using the same candidate order across budgets.
    indices=torch.rand((len(x),256),generator=g,device='cuda').argsort(1)
    for k in (1,8,100):
        top=indices[:,:k]
        picks['search'+str(k)]=top.gather(1,table[2].gather(1,top).argmax(1,keepdim=True)).squeeze(1)
    for key,model in models.items():
        z=model(x)
        picks[key]=z.argmax(1)
        for k in (4,8):
            top=z.topk(k,1).indices
            picks[key+str(k)]=top.gather(1,table[2].gather(1,top).argmax(1,keepdim=True)).squeeze(1)
    base=picks['search100']
    rows=torch.arange(len(x),device='cuda')
    for key,a in picks.items():
        m=measure(table,a)
        good=table[0,rows,a].bool()
        ref=table[0,rows,base].bool()
        common=good&ref
        m['lost_vs_100']=int((ref&~good).sum())
        m['won_vs_100']=int((good&~ref).sum())
        m['extra_capital_common']=float((table[1,rows,a]-table[1,rows,base])[common].mean()) if common.any() else None
        result[key]=m
    return result


@torch.no_grad()
def latency(engine,model,n=4096):
    cp=engine.cp
    tasks=arena.scenarios(n,373401)
    x=torch.as_tensor(arena.features(tasks),device='cuda')
    source=cp.asarray(tasks[0])
    sci=cp.asarray(tasks[1])
    target=cp.asarray(tasks[2])
    results={}
    for k in (1,4,8,100):
        times=[]
        for step in range(13):
            start=sync()
            if k==100:
                idx=torch.rand((n,256),device='cuda').topk(k,1).indices
            else:
                idx=model(x).topk(k,1).indices
            a=cp.from_dlpack(idx.to(torch.int32).contiguous())
            states=source if k==1 else cp.repeat(source,k,axis=1)
            result=engine.run(states,a.ravel())
            returns=arena.grade(cp,result.reshape(len(arena.s.OUTPUTS),n,k),sci[:,None],target[:,None])[2]
            best=returns.argmax(1)
            cp.take_along_axis(a,best[:,None],1)
            cp.cuda.get_current_stream().synchronize()
            elapsed=sync()-start
            if step>=2:
                times.append(elapsed)
        results[str(k)]=dict(batch_ms=round(float(np.median(times))*1000,4),missions_s=round(n/np.median(times)))
    return results


def run(cp,seed=2617):
    if cp.cuda.runtime.memGetInfo()[0]<6*1024**3:
        raise MemoryError('Insufficient room beside the resident job')
    torch.cuda.set_per_process_memory_fraction(.16)
    torch.manual_seed(seed)
    engine=arena.Engine(cp)
    report=dict(seed=seed,device=torch.cuda.get_device_name(),parity=arena.parity(engine))
    train=dataset(engine,16384,seed)
    valid=dataset(engine,4096,seed+433)
    report['training_rollouts_s']=train[-1]
    model=Policy().cuda()
    models={}
    times={'expert':fit(model,train,'expert',110)}
    models['expert']=model
    with torch.no_grad():
        anchor=F.softmax(model(train[0]),1)
    for name in ('rl','distill','anchored','lowrank'):
        candidate=copy.deepcopy(model)
        if name=='lowrank':
            candidate.adapt()
        times[name]=fit(candidate,train,name,450,anchor if name in ('anchored','lowrank') else None)
        models[name]=candidate
    report['train']=times
    report['validation']=evaluate(models,valid,813)
    methods=('rl','distill','anchored','lowrank')
    selected=max(methods,key=lambda k:(report['validation'][k]['success'],report['validation'][k]['reward']))
    report['selected']=selected
    report['timing']=latency(engine,models[selected])
    # No changes after selection. Fresh scenarios and a separate distribution shift.
    for name,hard in [('test',False),('shift',True)]:
        report[name]=evaluate(models,dataset(engine,8192,seed+850+int(hard),hard),470+int(hard))
    report['peak_torch_mib']=round(torch.cuda.max_memory_allocated()/2**20,2)
    return report


if __name__=='__main__':
    import cupy as cp
    print(json.dumps(run(cp),allow_nan=False))
