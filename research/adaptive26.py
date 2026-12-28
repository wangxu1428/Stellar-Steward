"""Verified fallback evaluation using only feasible plans from the simulator."""
import numpy as np
import torch
if __package__:
    from . import arena26 as arena
    from .trainer26 import sync
else:
    import arena26 as arena
    from trainer26 import sync


@torch.no_grad()
def benchmark(cp,model,seed,hard,n=8192):
    task=arena.scenarios(n,seed,hard)
    features=torch.as_tensor(arena.features(task),device='cuda')
    x,science,reserve=map(cp.asarray,task)
    e=arena.Engine(cp)
    rows=cp.arange(n)
    results={}
    outputs={}

    def score(ids,idx):
        b,k=idx.shape
        # Device broadcast avoids repeat-count synchronization. Same state for all candidates.
        packed=cp.broadcast_to(x[:,ids,None],(14,b,k)).reshape(14,-1)
        out=e.run(packed,idx.reshape(-1))
        ok,cost,r=arena.grade(cp,out.reshape(out.shape[0],b,k),science[ids,None],reserve[ids,None])
        j=r.argmax(1)
        return cp.stack((ok[cp.arange(b),j],cost[cp.arange(b),j],r[cp.arange(b),j]),axis=0)

    def search(ids):
        # Deterministic held-out permutation per state, shared with exact fallback.
        a=(ids*73+seed)%128*2+1
        offset=(ids*97+seed*113)%256
        return ((a[:,None]*cp.arange(100)+offset[:,None])%256).astype(cp.int32)

    def evaluate(key):
        if key=='search100':
            return score(rows,search(rows)),100*n
        logits=model(features)
        first=cp.from_dlpack(logits.topk(1,dim=1).indices.to(torch.int32).contiguous())
        if key=='one':
            return score(rows,first),n
        if key=='one_fallback':
            idx=first
        else:
            # Retain early postures, vary late capital conservation.
            # Enumerate the two early modes for 16 cheap routes, plus the model's pick.
            routes=cp.broadcast_to(cp.arange(16,dtype=cp.int32)[None,:]+240,(n,16))
            idx=cp.concatenate((first,routes),axis=1)
        answer=score(rows,idx)
        todo=cp.flatnonzero(answer[0]==0)
        if todo.size:
            alt=score(todo,search(todo))
            answer[:,todo]=cp.where(alt[2]>answer[2,todo],alt,answer[:,todo])
        return answer,n*idx.shape[1]+100*int(todo.size)

    for key in ('search100','one','one_fallback','reserve_fallback'):
        times=[]
        for j in range(9):
            t=sync()
            out,count=evaluate(key)
            elapsed=sync()-t
            if j>=2:
                times.append(elapsed)
        outputs[key]=cp.asnumpy(out)
        a=outputs[key]
        ref=outputs['search100']
        won=a[0]==1
        common=won&(ref[0]==1)
        results[key]=dict(count=count/n,n=n,success=int(won.sum()),rate=float(won.mean()),
             lost=int((~won&(ref[0]==1)).sum()),extra=int((won&(ref[0]==0)).sum()),
             capital=float(a[1,won].mean()),capital_delta=float((a[1,common]-ref[1,common]).mean()),
             ms=round(float(np.median(times))*1000,3))
        if key.endswith('fallback') and results[key]['lost']:
            raise AssertionError('Lost a verified success')
    return results
