"""Run with python -m research.calibrate54 DIRECTORY on the isolated GPU worker."""
import hashlib
import json
from pathlib import Path
import sys
import torch
from .joint54 import load, replay, acts, carry, S
from .ledger54 import audit
from .lots54 import candidates, validate
from .opening54 import evaluate, forecast


def scalar_check(xs,device):
    a,v,p,_=xs
    n=0
    inputs=[torch.from_numpy(x).to(device) for x in xs[:3]]
    x,vol,price=inputs
    market,_=acts(vol,price)
    steps=x[:,1:,:,8:16]-x[:,1:,:,28:36]+market
    snapshots=carry(x[:,0,:,:8],steps[None])
    monthly=(x[:,:-1,:,:8]+steps).clamp_min(0)
    monthly[...,5].clamp_max_(1000*S)
    monthly=monthly.cpu().numpy()
    expected={t:b[0].cpu().numpy() for t,b in snapshots.items()}
    for arm in range(3):
        for seat in range(11):
            balance=list(map(int,a[arm,0,seat,:8]))
            for t in range(1,241):
                row=a[arm,t,seat]
                goods=[0]*8
                currency=0
                known=True
                for j in range(10):
                    du=int(v[arm,t,seat,j])-int(v[arm,t-1,seat,j])
                    rate=int(p[arm,t-1,seat,j])
                    if du and rate<0:
                        known=False
                    amount=du if j<5 else -du
                    goods[j%5]+=amount
                    currency-=amount*rate
                if known:
                    goods[6]=(abs(currency)//S)*(1 if currency>=0 else -1)
                for j,opening in enumerate(a[arm,t-1,seat,:8]):
                    if opening<0:
                        continue
                    change=int(row[j+8])+goods[j]-int(row[j+28])
                    def advance(stock):
                        y=max(0,stock+change)
                        return min(y,1000*S) if j==5 else y
                    balance[j]=advance(balance[j])
                    if advance(int(opening))!=monthly[arm,t-1,seat,j]:
                        raise ArithmeticError('monthly scalar mismatch')
                    if t in expected and balance[j]!=expected[t][arm,seat,j]:
                        raise ArithmeticError('carry mismatch')
                    n+=1
    return n


def run(path):
    xs=load(path)
    data=json.loads((path/'evidence.json').read_bytes())
    def check(device):
        a,v,p,e=[torch.from_numpy(x).to(device) for x in xs]
        # Mutating the entire future must have no effect at this origin.
        def opening(x):
            return forecast(x[:,:121,:,:27].unfold(1,4,1)[:,-1:])
        changed=a.clone()
        changed[:,121:]=777
        changed[...,27:]=888
        base=opening(a)
        altered=opening(changed)
        if any(not torch.equal(x,altered[k]) for k,x in base.items()):
            raise ArithmeticError('future or settlement leakage')
        return dict(replay=replay(a,v,p),forecast=evaluate(a,e),audit=audit(data,device),
                    lot_checks=validate(a,v,p))
    result=check('cuda')
    if result!=check('cpu'):
        raise ArithmeticError('GPU and CPU differ')
    result['invoices']=candidates(data)
    result['scalar_checks']=scalar_check(xs,'cuda')
    result['device']=torch.cuda.get_device_name()
    result['peak_bytes']=torch.cuda.max_memory_allocated()
    result['digests']={f.name:hashlib.sha256(f.read_bytes()).hexdigest()
                       for f in path.iterdir() if f.suffix in {'.xz','.json'} and f.is_file()}
    return result


if __name__=='__main__':
    torch.set_num_threads(1)
    torch.cuda.set_per_process_memory_fraction(.025)
    print(json.dumps(run(Path(sys.argv[1])),sort_keys=True))
