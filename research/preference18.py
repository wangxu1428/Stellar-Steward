"""Synthetic paired preference training with a frozen policy and rank-3 update.

Each winning action is compared with every other legal action under common
random shocks. Penalize changes to the reference distribution on openings
where the reference already made the teacher's choice. Test new openings
and fresh shocks. No private checkpoint, examples or inference code needed.
"""
import json
import numpy as np
if __package__:
    from . import warstress18 as war,robust18 as r
else:
    import warstress18 as war,robust18 as r


def features(xp,x):
    a=x.astype(xp.float64)
    force=a[:,0]/a[:,1]
    capacity=xp.minimum(a[:,2]/92,a[:,7]*(1+2.5*a[:,8])*7.5)
    rows=[force,force*a[:,13],a[:,10]*force,capacity,capacity/a[:,1],
          a[:,4]/a[:,6],a[:,3]/a[:,6],a[:,5]/a[:,6],a[:,15]*a[:,10]]
    return xp.concatenate([a,xp.stack(rows,axis=1)],axis=1)


def softmax(xp,z):
    p=xp.exp(z-z.max(1,keepdims=True))
    return p/p.sum(1,keepdims=True)


def data(xp,model,n,seed,hard,draws,fast):
    x=war.war17.sample(xp,n,seed,shift=hard)[0]
    shocks=war.shock(xp,n*draws,seed+1)
    if fast:
        if __package__:
            from . import fused18
        else:
            import fused18
        shocks=tuple(s.astype(xp.float64) for s in shocks)
        teacher=fused18.utility(xp,x,shocks,draws)
    else:
        teacher=war.simulate(xp,xp.repeat(x,draws,axis=0),shocks)['utility']
    y=teacher.reshape(n,draws,8).mean(1)
    legal=r.legal(xp,'war17',x)
    if not xp.array_equal(xp.isfinite(y),legal):
        raise ValueError('Inconsistent action masks')
    base=xp.where(legal,r.scores(xp,model,x)/8,-xp.inf)
    return features(xp,x),base,y


def transform(xp,x,mu,scale):
    return xp.concatenate([xp.ones((len(x),1)),(x-mu)/scale],axis=1)


def apply_adapter(xp,x,base,params):
    """Merge the two low-rank factors without touching frozen parameters."""
    mu,scale,left,right=(xp.asarray(v,dtype=xp.float64) for v in params)
    if (mu.shape!=(25,) or scale.shape!=mu.shape or left.shape!=(26,3) or
            right.shape!=(3,8) or base.shape!=(len(x),8) or not (scale>0).all()):
        raise ValueError('Unexpected adapter layout')
    change=transform(xp,x,mu,scale)@(left@right)
    if not xp.isfinite(change).all():
        raise ValueError('Invalid adapter values')
    return base+change


def predict(xp,frozen,states,params):
    legal=r.legal(xp,'war17',states)
    base=xp.where(legal,r.scores(xp,frozen,states)/8,-xp.inf)
    if not legal.any(1).all():
        raise ValueError('No feasible action')
    return apply_adapter(xp,features(xp,states),base,params).argmax(1)


def fit(xp,train,anchor,steps=100):
    x,base,y=train
    mu=x.mean(0)
    scale=xp.maximum(1e-6,x.std(0))
    h=transform(xp,x,mu,scale)
    rng=xp.random.RandomState(18072)
    w=[rng.normal(0,.04,(h.shape[1],3)),xp.zeros((3,8))]
    mom=[xp.zeros_like(a) for a in w]
    var=[xp.zeros_like(a) for a in w]
    ref=softmax(xp,base)
    top=y.argmax(1)
    ix=xp.arange(len(x))
    stable=(top==base.argmax(1))[:,None]
    weights=xp.where(xp.isfinite(y),xp.minimum(1.,(y[ix,top,None]-y)/4),0)
    for step in range(1,steps+1):
        q=h@w[0]
        z=base+q@w[1]
        # Pairwise logistic objective, with no loss for illegal or tied actions.
        grad=weights/(1+xp.exp(xp.clip(z[ix,top,None]-z,-40,40)))
        grad[ix,top]=-grad.sum(1)
        grad+=anchor*stable*(softmax(xp,z)-ref)
        grad/=len(h)
        delta=[h.T@(grad@w[1].T),q.T@grad]
        for k,g in enumerate(delta):
            mom[k]=.9*mom[k]+.1*g
            var[k]=.999*var[k]+.001*g*g
            w[k]-=.04*(mom[k]/(1-.9**step))/(xp.sqrt(var[k]/(1-.999**step))+1e-8)
    return mu,scale,*w


def evaluate(xp,test,models):
    x,base,y=test
    rows={'frozen':base}
    for name,(mu,scale,left,right) in models.items():
        h=transform(xp,x,mu,scale)
        rows[name]=base+(h@left)@right
        if not xp.allclose(rows[name],apply_adapter(xp,x,base,models[name]),rtol=1e-10,atol=1e-10):
            raise ArithmeticError('Delta merge mismatch')
    best=y.argmax(1)
    prior=base.argmax(1)
    result={}
    for name,z in rows.items():
        pick=z.argmax(1)
        val=y[xp.arange(len(x)),pick]
        if not xp.isfinite(val).all():
            raise ArithmeticError('Invalid action')
        result[name]=dict(n=len(x),utility=float(val.mean()),correct=int((pick==best).sum()),
                          regressed=int(((pick!=best)&(prior==best)).sum()),
                          repaired=int(((pick==best)&(prior!=best)).sum()),
                          blockades=int((pick==4).sum()))
    return result


def run(xp,model,n=32768,draws=16,fast=True,steps=100):
    pairs=[data(xp,model,n,seed,hard,draws,fast) for seed,hard in [(18901,False),(18911,True)]]
    train=tuple(xp.concatenate((a,b)) for a,b in zip(*pairs))
    models={name:fit(xp,train,reg,steps) for name,reg in [('paired',0.),('anchored',.25)]}
    reports={k:evaluate(xp,data(xp,model,n,s,d,draws,fast),models)
             for k,s,d in [('normal',18931,False),('hard',18941,True)]}
    return reports,models


if __name__=='__main__':
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser()
    p.add_argument('--frozen',type=Path,default=Path('advanced/war17.npz'))
    args=p.parse_args()
    import cupy as xp
    frozen=r.load(xp,'war17',args.frozen)
    report,models=run(xp,frozen)
    weights={name:[xp.asnumpy(a).tolist() for a in params] for name,params in models.items()}
    print(json.dumps(dict(report=report,models=weights),allow_nan=False))
