"""Distil computed inventory policies. No demonstration actions or player data."""
import time
from pathlib import Path
import argparse
import json
import numpy as np
import torch
from torch import nn
from safetensors.torch import save_file,load_file
if __package__:
    from .finance30 import solve,rollout,confidence_check,structure,WIDTH,STATES
else:
    from finance30 import solve,rollout,confidence_check,structure,WIDTH,STATES


def features(cases,idx,left):
    p=idx//WIDTH-2
    stock=idx%WIDTH
    z=cases/cases[:,:1]
    return torch.cat([z[:,:4],z[:,5:],torch.stack([
        stock/8,left/24,p/100,(p==-2).float(),(p==-1).float(),(p==0).float(),
        (stock==0).float(),(stock==1).float(),(p%25)/25],1)],1)


def net():
    return nn.Sequential(nn.Linear(17,96),nn.SiLU(),nn.Linear(96,96),nn.SiLU(),nn.Linear(96,6)).cuda()


@torch.no_grad()
def predict(m,config,legal,nxt,horizon=24):
    idx=torch.full((len(config),),4,device='cuda',dtype=torch.long)
    outputs=[]
    for t in range(horizon):
        x=features(config,idx,torch.full_like(idx,horizon-t))
        a=m(x).masked_fill(~legal[idx],-torch.inf).argmax(1)
        outputs.append(a)
        idx=nxt[idx,a]
    return torch.stack(outputs).cpu().numpy()


def evaluate(config,names,top,seq,pred,constrained):
    results={}
    traces=[]
    for i,(c,r) in enumerate(zip(config,names)):
        result=results.setdefault(r,dict(n=0,profit=0,loss=0,tie=0,dp_wins=0,discover=0,
            buy_after_sale=0,dp_buy_after_sale=0,closed=0,margin=0.,ceiling=0.,defaults=0,
            over_constrained=0,under_constrained=0,controlled=0,optimal_controlled=0))
        # Rule restores balance after using free stock, preserving one unit.
        stock=np.arange(STATES)%WIDTH
        safe=np.broadcast_to(np.where(stock>1,0,5),seq[:,i].shape)
        baseline,_=rollout(c,safe)
        actual,path=rollout(c,np.broadcast_to(pred[:,i,None],seq[:,i].shape))
        optimal,chosen=rollout(c,seq[:,i])
        best_safe,safe_trace=rollout(c,constrained[:,i])
        if any(z[3]!=-2 or z[4] for z in safe_trace) or best_safe>optimal+.001:
            raise ArithmeticError('Unsafe benchmark')
        if actual>optimal+.001 or baseline>optimal+.001:
            raise ArithmeticError('Action replay exceeded the optimum')
        def sold_then_bought(p):
            sale=False
            for a,*_ in p:
                if a.startswith('sell'):
                    sale=True
                elif sale and a.startswith('buy'):
                    return True
            return False
        spread=(actual-baseline)/c[0]
        result['n']+=1
        result['profit' if spread>1e-4 else 'loss' if spread<-.0001 else 'tie']+=1
        result['margin']+=float(spread)
        result['ceiling']+=float((optimal-baseline)/c[0])
        result['dp_wins']+=int(optimal>baseline+.001)
        result['buy_after_sale']+=int(sold_then_bought(path))
        result['dp_buy_after_sale']+=int(sold_then_bought(chosen))
        result['defaults']+=int(path[-1][3]==100)
        result['closed']+=int(path[-1][3]==-2)
        result['over_constrained']+=int(actual>best_safe+.001)
        result['under_constrained']+=int(actual<best_safe-.001)
        def managed(trace):
            return (trace[-1][3]==-2 and sold_then_bought(trace)
                    and any(q[0].startswith('buy') and q[2]>0 and q[3]<q[2] for q in trace))
        result['controlled']+=int(managed(path) and actual>best_safe+.001)
        result['optimal_controlled']+=int(managed(chosen) and optimal>best_safe+.001)
        # Count only positive, resolved entry and exit sequences as discoveries.
        if spread>.0001 and any(x[3]>=15 for x in path) and path[-1][3]==-2:
            result['discover']+=1
            if len(traces)<3 and managed(path) and actual>best_safe+.001:
                traces.append(dict(resource=r,config=c,margin=spread,
                    above_constrained=actual-best_safe,trace=path))
    return dict(summary=results,examples=traces)


def study(spec,out,seed=3011):
    torch.manual_seed(seed+27000)
    rng=np.random.default_rng(seed)
    def sample(n):
        data=[]
        names=[]
        for name,choices in spec.items():
            for _ in range(n):
                ask,bid,benefit,*stage=choices[int(rng.integers(len(choices)))]
                # Counterfactual task variation, never calibrated frequencies.
                benefit*=rng.uniform(.2,1.8)
                penalties=rng.uniform(.5,1.6)
                data.append([ask,bid,ask*rng.uniform(.7,1.7),ask*rng.uniform(.02,1.25),
                             ask*100]+[benefit+x*penalties for x in stage])
                names.append(name)
        return data,names
    start=time.perf_counter()
    train,_=sample(96)
    test,names=sample(48)
    v,seq=solve(train,device='cuda')
    confidence_check(train,v,seq)
    y=torch.as_tensor(seq,dtype=torch.long,device='cuda')
    x=torch.as_tensor(train,dtype=torch.float32,device='cuda')
    *_,mask,nxt=structure()
    mask=torch.as_tensor(mask,device='cuda')
    nxt=torch.as_tensor(nxt,device='cuda')
    m=net()
    opt=torch.optim.AdamW(m.parameters(),lr=.003,fused=True)
    torch.cuda.synchronize()
    when=time.perf_counter()
    for step in range(1000):
        ids=torch.randint(len(x),(1024,),device='cuda')
        t=torch.randint(24,(1024,),device='cuda')
        pos=torch.randint(STATES-WIDTH,(1024,),device='cuda')
        pos[:512]%=WIDTH*29
        logits=m(features(x[ids],pos,24-t)).masked_fill(~mask[pos],-torch.inf)
        loss=nn.functional.cross_entropy(logits,y[t,ids,pos])
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
    torch.cuda.synchronize()
    elapsed=time.perf_counter()-when
    save_file(m.state_dict(),str(out))
    m=net()
    m.load_state_dict(load_file(str(out)))
    v,seq=solve(test,device='cuda')
    confidence_check(test,v,seq)
    pred=predict(m,torch.as_tensor(test,dtype=torch.float32,device='cuda'),mask,nxt)
    _,constrained=solve(test,device='cuda',no_entry=True)
    report=evaluate(test,names,v,seq,pred,constrained)
    report.update(seconds=time.perf_counter()-start,updates_s=1024000/elapsed,
                  n_train=len(train),n_test=len(test),device=torch.cuda.get_device_name())
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('scenarios',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    print(json.dumps(study(json.loads(args.scenarios.read_text()),args.out),allow_nan=False))
