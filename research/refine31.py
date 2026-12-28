"""A100 continuation of the six-action policy. All episodes are synthetic."""
from pathlib import Path
import json
import os
import sys
import time
import numpy as np
import torch
from safetensors.torch import load_file,save_file
if __package__:
    from . import finance30 as f,learn30 as l
else:
    import finance30 as f,learn30 as l

ROOT=Path(__file__).resolve().parent
def sample(spec,n,seed):
    rng=np.random.default_rng(seed)
    result=[]
    for choices in spec.values():
        x=np.asarray(choices)[rng.integers(len(choices),size=n)]
        ask=x[:,0]
        result.append(np.column_stack((ask,x[:,1],ask*rng.uniform(.7,1.7,n),
            ask*rng.uniform(.02,1.25,n),ask*100,
            x[:,2:3]*rng.uniform(.2,1.8,(n,1))+x[:,3:]*rng.uniform(.5,1.6,(n,1)))))
    return np.concatenate(result).astype('float32')


def tables():
    return tuple(torch.as_tensor(x,device='cuda') for x in f.structure())


@torch.no_grad()
def teacher(c,t,h,guard=False):
    p,s,qty,divert,lost,legal,nxt=t
    ask,bid,alt,pain,default=[x[:,None,None] for x in c[:,:5].T]
    if guard:
        legal=legal & ((p!=-2)[:,None] | (~lost & ((nxt//f.WIDTH-2)==-2)))
    flow=torch.where(qty>0,-qty*ask,-qty*bid)-divert*alt-lost*(ask+pain)
    effect=c[:,5:][:,p.clamp(0,99)//25]*((p>=0)&(p<100))
    base=(flow+effect[:,:,None]).masked_fill(~legal,-torch.inf)
    term=s*bid[:,:,0]-torch.where(p>=0,(p.clamp(0,99)+4)//5+1,0)*alt[:,:,0]
    term=torch.where(p==100,-default[:,:,0],term)
    v=term
    q=None if guard else torch.empty((h,len(c),f.STATES,6),device='cuda')
    for i in range(h):
        value=base+v[:,nxt]
        v=torch.where(p==100,-default[:,:,0],value.amax(2))
        if not guard:
            q[i]=value
    return v,q


@torch.no_grad()
def play(m,x,t,q):
    h=len(q)
    mask,nxt=t[-2:]
    ids=torch.arange(len(x),device=x.device)
    idx=torch.full_like(ids,4)
    positions=[]
    losses=[]
    acts=[]
    for i in reversed(range(h)):
        positions.append(idx)
        inp=l.features(x,idx,torch.full_like(idx,i+1))
        a=m(inp).masked_fill(~mask[idx],-torch.inf).argmax(1)
        row=q[i,ids,idx]
        losses.append(torch.where(idx>=f.STATES-f.WIDTH,0.,row.amax(1)-row[ids,a]))
        acts.append(a)
        idx=nxt[idx,a]
    return torch.stack(losses),torch.stack(positions),idx,torch.stack(acts)


def train(m,opt,x,t,q,steps,batch):
    h,n=len(q),len(x)
    loss,pos,_,_=play(m,x,t,q)
    # DAgger-style correction of actual mistakes. Highest lost value per trajectory.
    hard=(loss/x[:,0]).argmax(0)
    ids=torch.arange(n,device='cuda')
    missed=pos[hard,ids]
    elapsed=torch.cuda.Event(enable_timing=True)
    end=torch.cuda.Event(enable_timing=True)
    elapsed.record()
    def step():
        k=batch//2
        b=torch.randint(n,(batch,),device='cuda')
        i=torch.randint(h,(batch,),device='cuda')
        state=torch.randint(f.STATES-f.WIDTH,(batch,),device='cuda')
        state[:k]%=f.WIDTH*32
        state[k:k+k//2]=missed[b[k:k+k//2]]
        i[k:k+k//2]=h-1-hard[b[k:k+k//2]]
        # Quarter of each batch samples the incumbent's visited states.
        state[k+k//2:]=pos[h-1-i[k+k//2:],b[k+k//2:]]
        state.clamp_max_(f.STATES-f.WIDTH-1)
        cfg=x[b]
        values=q[i,b,state]
        regret=(values.amax(1,keepdim=True)-values)/cfg[:,:1]
        # Soft targets preserve ties. Penalize expensive errors more strongly.
        target=torch.softmax(-regret*25,1)
        logits=m(l.features(cfg,state,i+1)).masked_fill(~t[-2][state],-1e6)
        objective=(-(target*logits.log_softmax(1)).sum(1)
                   +(logits.softmax(1)*regret.clamp_max(10)).sum(1)).mean()
        opt.zero_grad(set_to_none=True)
        objective.backward()
        opt.step()
        return objective
    for _ in range(4):
        step()
    g=torch.cuda.CUDAGraph()
    with torch.cuda.graph(g):
        objective=step()
    for i in range(steps-4):
        g.replay()
    end.record()
    end.synchronize()
    if not torch.isfinite(objective):
        raise ArithmeticError('nonfinite training loss')
    return dict(samples_s=round(steps*batch*1000/elapsed.elapsed_time(end)),
                train_mistakes=int((loss.amax(0)>.001).sum()),loss=float(objective.detach()))


@torch.no_grad()
def assess(models,c,t,h):
    x=torch.as_tensor(c,device='cuda')
    v,q=teacher(x,t,h)
    optimum=v[:,4]
    safe=teacher(x,t,h,True)[0][:,4]
    # Independent reference, including scalar replay and matched horizon.
    ref,policy=f.solve(c[:8],h,device='cuda')
    f.confidence_check(c[:8],ref,policy)
    np.testing.assert_allclose(ref,v[:8].cpu().numpy(),rtol=1e-5,atol=.001)
    if (safe>optimum+.001).any():
        raise ArithmeticError('constrained optimum')
    scores={}
    report={}
    for key,m in models.items():
        loss,_,idx,act=play(m,x,t,q)
        value=optimum-loss.sum(0)
        if not torch.isfinite(value).all():
            raise ArithmeticError('nonfinite score')
        replay=act[:,:8].cpu().numpy()
        for j in range(8):
            actual,_=f.rollout(c[j],np.broadcast_to(replay[:,j,None],(h,f.STATES)))
            if not np.isclose(actual,float(value[j]),rtol=1e-5,atol=.002):
                raise ArithmeticError('independent replay mismatch')
        scores[key]=value/x[:,0]
        report[key]=dict(regret=float((loss.sum(0)/x[:,0]).mean()),
            above_safe=int((value>safe+.001).sum()),below_safe=int((value<safe-.001).sum()),
            closed=int((idx<f.WIDTH).sum()),defaults=int((idx>=f.STATES-f.WIDTH).sum()))
    for k in ('seed','best'):
        diff=scores['candidate']-scores[k]
        report['vs_'+k]=dict(higher=int((diff>.001).sum()),lower=int((diff<-.001).sum()),
             mean=float(diff.mean()),stderr=float(diff.std()/len(c)**.5))
    return report


def qualifies(reports):
    if set(reports)!={24,36,48}:
        return False
    return all(r['vs_best']['mean']>2*r['vs_best']['stderr'] and
               r['candidate']['defaults']<=r['best']['defaults'] and
               r['candidate']['closed']>=r['best']['closed'] for r in reports.values())


def save(path,obj):
    tmp=path.with_suffix('.part')
    tmp.write_text(json.dumps(obj,allow_nan=False))
    tmp.replace(path)


def main(deadline,pilot):
    assert 'A100' in torch.cuda.get_device_name()
    assert 38*1024**3<torch.cuda.get_device_properties(0).total_memory<42*1024**3
    torch.manual_seed(31107)
    torch.set_num_threads(2)
    spec=json.loads(Path('spec.json').read_bytes())
    assert len(spec)==8
    t=tables()
    models={k:l.net() for k in ['seed','best','candidate']}
    for m in models.values():
        m.load_state_dict(load_file('seed.safetensors'))
    best=models['best']
    m=models['candidate']
    opt=torch.optim.AdamW(m.parameters(),lr=.00035,capturable=True,fused=True)
    index=0
    accepted=0
    if Path('resume.pt').exists():
        ck=torch.load('resume.pt',weights_only=True,map_location='cuda')
        index=ck['index']
        accepted=ck['accepted']
        for k in ('candidate','best'):
            models[k].load_state_dict(ck[k])
        if ck['opt']['state']:
            opt.load_state_dict(ck['opt'])
        else:
            opt.param_groups[0]['lr']=ck['opt']['param_groups'][0]['lr']
        torch.cuda.set_rng_state(ck['rng'].cpu())
    start=time.monotonic()
    until=start+max(0,deadline-time.time())
    stream=torch.cuda.Stream()
    stream.wait_stream(torch.cuda.current_stream())
    while time.monotonic()<until-30 and not Path('STOP').exists():
        index+=1
        ts=time.monotonic()
        h=(24,36,48)[(index-1)%3]
        steps=192 if pilot else 1024
        n=128 if pilot else 1024
        with torch.cuda.stream(stream):
            x=torch.as_tensor(sample(spec,n,3100000+index),device='cuda')
            _,q=teacher(x,t,h)
            stat=train(m,opt,x,t,q,steps,8192 if pilot else 32768)
            del q,x
            val=sample(spec,256,71000000+index*3)
            score=assess(models,val,t,h)
            diff=score['vs_best']
            reviews={h:score}
            if diff['mean']>2*diff['stderr']:
                for j,span in enumerate(sorted({24,36,48}-{h}),1):
                    reviews[span]=assess(models,sample(spec,256,71000000+index*3+j),t,span)
            promote=qualifies(reviews)
            if promote:
                best.load_state_dict(m.state_dict())
                accepted=index
            elif diff['mean'] < -max(.05,3*diff['stderr']):
                m.load_state_dict(best.state_dict())
                opt=torch.optim.AdamW(m.parameters(),lr=.0002,capturable=True,fused=True)
            torch.cuda.synchronize()
        sec=time.monotonic()-ts
        row=dict(index=index,accepted=accepted,h=h,seconds=round(sec,3),training_cases=n*len(spec),
            evaluation_cases=len(val),steps=steps,device=torch.cuda.get_device_name(),
            extra_reviews={k:v for k,v in reviews.items() if k!=h},
            peak_mib=torch.cuda.max_memory_allocated()//2**20,metrics=score,**stat)
        if pilot or index%10==0 or promote or time.monotonic()>until-60 or Path('STOP').exists():
            torch.save(dict(index=index,accepted=accepted,best=best.state_dict(),candidate=m.state_dict(),
                            opt=opt.state_dict(),rng=torch.cuda.get_rng_state()),'state.tmp')
            os.replace('state.tmp','resume.pt')
            save_file(best.state_dict(),'best.tmp')
            os.replace('best.tmp','best.safetensors')
            save(Path('checkpoint.json'),row)
        with Path('progress.jsonl').open('a') as fobj:
            fobj.write(json.dumps(row,allow_nan=False)+'\n')
        save(Path('latest.json'),row)
        if pilot:
            break


if __name__=='__main__':
    import fcntl
    lock=open('worker.lock','w')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    main(float(sys.argv[1]),sys.argv[2]=='pilot')
