"""Research ablation with opening-time features only, same rewards and comparator.

Run python -B -m research.techpath17 --out NEW_FOLDER. Retain the unmodified
six-route experiment for a matched comparison with identical sample seeds.
"""
import argparse
import json
from pathlib import Path
import numpy as np
if __package__:
    from . import tech17,fit17
else:
    import tech17,fit17

DOMAIN='research_timing'
NAMES=tech17.NAMES


def encode(xp,x):
    if x.shape[1]!=47:
        raise ValueError('Research features changed')
    cards=x[:,5:].reshape(len(x),6,7)
    cost,weight,access,unlock,monthly,urgency,allowed=(cards[:,:,j] for j in range(7))
    speed=x[:,xp.asarray([4,2,3,3,4,2])]
    duration=cost*x[:,1:2]/speed
    margin=xp.maximum(x[:,0:1]-duration,0)
    chance=access*weight/(1+weight)
    # The network still has to learn the exchange rate between time,
    # unlock value, production and urgency. No rewards or chosen actions.
    columns=[xp.log1p(duration),duration/x[:,0:1],chance,urgency,
             xp.log1p(unlock*chance),xp.log1p(monthly*margin*chance),allowed]
    return xp.stack(columns,axis=2).reshape(len(x),-1).astype(xp.float32)


def sample(xp,n,seed,shift=False):
    x,y,b=tech17.sample(xp,n,seed,shift)
    return encode(xp,x),y,b


def experiment(xp,out,seed):
    out.mkdir(exist_ok=False,parents=True)
    report=dict(seed=seed,train=65536,eval=16384,epochs=12,device='CPU',deployed=False)
    if xp is not np:
        name=xp.cuda.runtime.getDeviceProperties(0)['name']
        report['device']=name.decode() if isinstance(name,bytes) else name
    import sys
    for key,module in [('original',tech17),('timing',sys.modules[__name__])]:
        training=fit17.sample(module,xp,report['train'],seed)
        model=fit17.fit(xp,training,seed=seed+1,epochs=report['epochs'],batch=2048)
        path=out/(key+'.npz')
        fit17.save(xp,model,module,path)
        restored=fit17.load(xp,module,path)
        report[key]={}
        for i,group in enumerate(['holdout','shift']):
            report[key][group]=fit17.score(xp,restored,
                fit17.sample(module,xp,report['eval'],seed+2+i,shift=bool(i)))
    (out/'summary.json').write_text(json.dumps(report,allow_nan=False),'utf8')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--seed',type=int,default=17246)
    args=parser.parse_args()
    import cupy as cp
    print(json.dumps(experiment(cp,args.out,args.seed),allow_nan=False))
