"""Symmetric research comparisons. No current or future utility as a feature."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
if __package__:
    from . import tech17, techpath17, fit17
else:
    import tech17, techpath17, fit17

DOMAIN='research_pair'
NAMES=('left','right')


def inputs(xp,a,b):
    return xp.concatenate([a,b,a-b],axis=-1).astype(xp.float32)


def training_pairs(xp,data,seed):
    x,v,_=data
    rows=xp.arange(len(x))
    rng=np.random.default_rng(seed)
    # Pick two different legal options without using returns to select the pair.
    order=xp.argsort(xp.where(xp.isfinite(v),xp.asarray(rng.random(v.shape)),xp.inf),axis=1)
    i,j=order[:,0],order[:,1]
    ok=xp.isfinite(v[rows,j])
    cards=techpath17.encode(xp,x).reshape(-1,6,7)
    values=xp.stack([v[rows,i],v[rows,j]],1)
    return inputs(xp,cards[rows,i],cards[rows,j])[ok],values[ok],None


def choose(xp,model,x,legal):
    if legal.shape!=(len(x),6) or not legal.any(1).all():
        raise ValueError('Missing research alternatives')
    cards=techpath17.encode(xp,x).reshape(-1,6,7)
    i,j=np.triu_indices(6,1)
    a,b=cards[:,i],cards[:,j]
    def margin(u,v):
        z=inputs(xp,u,v).reshape(-1,len(model['mean']))
        scores=fit17._forward(xp,model,(z-model['mean'])/model['std'])[2]
        return (scores[:,0]-scores[:,1]).reshape(len(x),-1)
    # Antisymmetrize, excluding unavailable competitors even from tie breaks.
    score=(margin(a,b)-margin(b,a))*.5
    if not xp.isfinite(score).all():
        raise ValueError('Invalid research comparison')
    score=xp.where(legal[:,i] & legal[:,j],score,0)
    votes=xp.zeros(legal.shape,dtype=xp.float32)
    for idx,(a_id,b_id) in enumerate(zip(i,j)):
        votes[:,int(a_id)]+=xp.sign(score[:,idx])
        votes[:,int(b_id)]-=xp.sign(score[:,idx])
    return xp.where(legal,votes,-xp.inf).argmax(1)


def run(xp,path,seed):
    path.mkdir(parents=True,exist_ok=False)
    name=xp.cuda.runtime.getDeviceProperties(0)['name']
    report=dict(device=name.decode() if isinstance(name,bytes) else name,seed=seed,training=65536,
                epochs=12,deployed=False,source='synthetic')
    pairs=training_pairs(xp,fit17.sample(tech17,xp,65536,seed),seed+1)
    report['legal_pairs']=len(pairs[0])
    model=fit17.fit(xp,pairs,seed=seed+2,epochs=12,batch=2048)
    dst=path/'pair.npz'
    fit17.save(xp,model,sys.modules[__name__],dst)
    model=fit17.load(xp,sys.modules[__name__],dst)
    for idx,key in enumerate(('holdout','shift')):
        x,y,b=fit17.sample(tech17,xp,16384,seed+idx+3,bool(idx))
        select=choose(xp,model,x,xp.isfinite(y))
        rows=xp.arange(len(x))
        chosen=y[rows,select]
        baseline=y[rows,b]
        gain=chosen-baseline
        if not xp.isfinite(gain).all():
            raise ValueError('Illegal selection')
        report[key]=dict(cases=len(x),gain=float(gain.mean()),wins=int((gain>0).sum()),
                         losses=int((gain<0).sum()),baseline_optimal_rate=float((baseline==y.max(1)).mean()),
                         optimal_rate=float((chosen==y.max(1)).mean()))
    (path/'summary.json').write_text(json.dumps(report,allow_nan=False),'utf8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--seed',type=int,default=17346)
    args=p.parse_args()
    import cupy
    print(json.dumps(run(cupy,args.out,args.seed)))
