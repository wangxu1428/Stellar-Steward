"""Mixed-regime utility distillation for synthetic population and war choices.

python -B -m research.robust18 --backend cuda --frozen models17 --out robust18

Inference takes only opening features in the original FEATURE_NAMES order.
A caller may additionally restrict legal actions. The host solves small ridge
systems, while scenario generation, large design matrices, sufficient statistics,
and inference run on the selected backend. No game actions or live updates.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time

if __name__=='__main__':
    for var in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):
        os.environ[var]='1'
import numpy as np
if __package__:
    from . import fit17,pop17,war17
else:
    import fit17,pop17,war17

MODULES={'war17':war17,'pop17':pop17}
MOVES=((0,1),(0,2),(1,0),(1,2),(2,0),(2,1))
VERSION='mixed-ridge-18-v1'


def _inputs(xp,name,x):
    if (name not in MODULES or not isinstance(x,xp.ndarray) or x.ndim!=2 or
            x.shape[1]!=len(MODULES[name].FEATURE_NAMES) or not xp.isfinite(x).all()):
        raise ValueError('Invalid opening features')


def legal(xp,name,x):
    """Reconstruct simulator eligibility without future utility labels."""
    _inputs(xp,name,x)
    x=x.astype(xp.float32,copy=False)
    if name=='war17':
        own,enemy,alloy,_,energy,_,_,docks,_,_,_,_,people,ready,_,_=x.T
        yes=xp.ones(len(x),dtype=bool)
        return xp.stack([yes,own>=enemy*.20,ready<.985,(alloy>=92)&(docks>=1),
                         (own>=enemy*.27)&(ready>=.52),(people<.95)&(energy>=100),
                         energy>=100,yes],axis=1)
    world=x[:,:30].reshape(-1,3,10)
    pop,hab,head,jobs,blocked=world[:,:,:5].transpose(2,0,1)
    move=[(blocked[:,s]<.5)&(blocked[:,t]<.5)&(pop[:,s]>2.2)&
          (head[:,t]>=.8)&(hab[:,t]>.2) for s,t in MOVES]
    job=(jobs>=.35)&(pop>1.)
    return xp.concatenate((xp.stack(move,axis=1),xp.repeat(job,3,axis=1)),axis=1)


def _war(xp,x):
    """Shared opening basis. Each of eight actions learns its own coefficients."""
    own,enemy,a,ai,e,ei,up,docks,mega,repair,_,price,people,ready,tired,dist=x.T
    opposition=xp.maximum(1.,enemy+1.)
    force=own/opposition
    ratio=force*ready
    # Ratios omit future losses. Repair headroom and funded reinforcements
    # encode separate bottlenecks so a large dock alone cannot imply supply.
    repairable=force*(1-ready)
    supply=xp.minimum(a/92.,docks*(1+2.5*mega)*7.5)
    surge=supply/opposition
    support=force*people
    rows=[xp.ones_like(own),own/100.,enemy/100.,a/1000.,ai/30.,e/1000.,
          ei/30.,up/20.,ready,repair*10.,people,dist,tired,tired*tired,
          enemy*tired/100.,e/(1000*xp.maximum(.1,price)),supply/10.,force,
          ratio,ratio**2,ratio**3,ratio*tired,ratio*tired**2,ratio**2*tired,
          repairable,repairable*xp.minimum(1.,repair*30.),repairable*tired,
          repairable*repair*10.,surge,surge*tired,surge*ratio,surge**2,
          support,support*tired,support*ratio,support**2,own*ready/100.]
    phi=xp.stack(rows,axis=1)[:,None,:]
    for i in range(len(war17.NAMES)):
        yield 'a'+str(i),[i],phi


def _pop(xp,x):
    """Pool each job type and every ordered migration across world labels."""
    w=x[:,:30].reshape(-1,3,10)
    pop,hab,head,_,_,food,energy,minerals,alloy,research=w.transpose(2,0,1)
    war,target=x[:,30],x[:,31]
    mean=[p.mean(1) for p in (food,energy,minerals,alloy)]
    common=[xp.ones(len(x)),pop.mean(1),head.mean(1),hab.mean(1),war,*mean]
    def basis(fields):
        shared=[xp.broadcast_to(z[:,None],fields[0].shape) for z in common]
        return xp.stack(shared+fields,axis=2)
    src,dst=zip(*MOVES)
    delta=hab[:,list(dst)]-hab[:,list(src)]
    yield 'move',list(range(6)),basis([delta,delta*war[:,None],*[delta*z[:,None] for z in mean]])
    for kind,pressure in enumerate((food,energy,None)):
        ids=[6+kind+3*i for i in range(3)]
        productive=hab*research
        fields=[hab,productive,target[:,None]*productive]
        if pressure is not None:
            avg=mean[kind][:,None]
            fields.extend((hab*pressure,hab*avg,productive*avg))
        yield 'job'+str(kind),ids,basis(fields)


def _design(xp,name,x):
    _inputs(xp,name,x)
    make=_war if name=='war17' else _pop
    return make(xp,x.astype(xp.float64,copy=False))


def scores(xp,model,x):
    """Unmasked, estimated utility scores. Use predict() for a legal choice."""
    name=model['module']
    out=xp.empty((len(x),len(MODULES[name].NAMES)),dtype=xp.float64)
    for key,ids,phi in _design(xp,name,x):
        out[:,ids]=xp.sum(phi*model[key],axis=2)
    if not xp.isfinite(out).all():
        raise ValueError('Nonfinite score')
    return out


def predict(xp,model,x,mask=None):
    valid=legal(xp,model['module'],x)
    if mask is not None:
        if mask.shape!=valid.shape or mask.dtype.kind!='b':
            raise ValueError('Bad action mask')
        valid &= mask
    if not valid.any(1).all():
        raise ValueError('No eligible action')
    return xp.where(valid,scores(xp,model,x),-xp.inf).argmax(1)


def _tail(xp,name,x):
    # Choose stressful opening conditions without selecting on reward.
    if name=='war17':
        difficulty=x[:,1]/xp.maximum(1.,x[:,0]*x[:,13])+x[:,14]+x[:,6]/x[:,3]
    else:
        w=x[:,:30].reshape(-1,3,10)
        difficulty=(w[:,:,4].mean(1)-w[:,:,1].mean(1)+x[:,30]*.5+
                    w[:,:,5:9].mean((1,2))+(w[:,:,2]<.8).mean(1))
    return xp.argsort(difficulty)[-len(x)//4:]


def _sample(xp,name,n,seed,regime):
    x,y,b=fit17.sample(MODULES[name],xp,n,seed,shift=regime!='normal')
    if not xp.array_equal(legal(xp,name,x),xp.isfinite(y)):
        raise ValueError('Eligibility rules changed')
    if regime=='tail':
        idx=_tail(xp,name,x)
        x,y,b=x[idx],y[idx],b[idx]
    return x,y,b


def _host(xp,v):
    return v if xp is np else xp.asnumpy(v)


def train(xp,name,n,seed):
    """Mixed ordinary and shifted draws plus a fresh difficult quartile."""
    if n<4 or n%4:
        raise ValueError('Need a positive multiple of four')
    grams={}
    for j,regime in enumerate(('normal','hard','tail')):
        x,y,_=_sample(xp,name,n,seed+j,regime)
        for key,ids,phi in _design(xp,name,x):
            target=y[:,ids]
            valid=xp.isfinite(target)
            # Avoid ragged indexing. Invalid targets contribute exactly zero.
            design=(phi*valid[:,:,None]).reshape(-1,phi.shape[-1])
            label=xp.where(valid,target,0).reshape(-1,1)
            xy=xp.concatenate((design,label),axis=1)
            grams[key]=grams.get(key,0)+xy.T@xy
    result={'module':name}
    for key,g in grams.items():
        g=_host(xp,g)
        if g[0,0]<1:
            raise ValueError('No legal examples')
        ridge=1e-6*g[0,0]
        result[key]=xp.asarray(np.linalg.solve(g[:-1,:-1]+ridge*np.eye(len(g)-1),g[:-1,-1]))
    return result


def save(xp,model,path):
    module=MODULES[model['module']]
    weights={k:_host(xp,v) for k,v in model.items() if k!='module'}
    with Path(path).open('xb') as f:
        np.savez(f,version=VERSION,module=model['module'],actions=module.NAMES,
                 features=module.FEATURE_NAMES,**weights)


def load(xp,name,path):
    source=MODULES[name]
    empty=np.ones((1,len(source.FEATURE_NAMES)),dtype=np.float64)
    keys={k:p.shape[2] for k,_,p in _design(np,name,empty)}
    model={'module':name}
    with np.load(path,allow_pickle=False) as f:
        if (f['module'].item()!=name or f['version'].item()!=VERSION or
                tuple(f['actions'])!=source.NAMES or tuple(f['features'])!=source.FEATURE_NAMES or
                set(f.files)!=set(keys)|{'version','module','actions','features'}):
            raise ValueError('Wrong policy schema')
        for k,width in keys.items():
            p=f[k]
            if p.shape!=(width,) or p.dtype!=np.float64 or not np.isfinite(p).all():
                raise ValueError('Invalid weights')
            model[k]=xp.asarray(p)
    return model


def evaluate(xp,name,old,model,host,n,seed,regime):
    x,y,b=_sample(xp,name,n,seed,regime)
    fixed=fit17.predict(xp,old,x,xp.isfinite(y))
    new=predict(xp,model,x)
    cpu=predict(np,host,_host(xp,x))
    mismatch=int(np.count_nonzero(cpu!=_host(xp,new)))
    rows=xp.arange(len(x))
    best=y.max(1)
    def histogram(idx):
        counts=np.bincount(_host(xp,idx),minlength=len(MODULES[name].NAMES))
        return dict(zip(MODULES[name].NAMES,counts.tolist()))
    def record(idx):
        values=y[rows,idx]
        regret=best-values
        return dict(utility=float(values.mean()),optimal_rate=float((values==best).mean()),actions=histogram(idx),
                    regret=float(regret.mean()),worst_5pct_regret=float(xp.sort(regret)[-max(1,len(x)//20):].mean()))
    gain=y[rows,new]-y[rows,fixed]
    return dict(cases=len(x),seed=seed,oracle=float(best.mean()),oracle_actions=histogram(y.argmax(1)),
                heuristic=record(b),frozen=record(fixed),
                robust=record(new),gain=float(gain.mean()),wins=int((gain>0).sum()),
                losses=int((gain<0).sum()),ties=int((gain==0).sum()),cpu_mismatches=mismatch)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backend',choices=('cuda','cpu'),default='cuda')
    p.add_argument('--frozen',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--train',type=int,default=65536)
    p.add_argument('--eval',type=int,default=32768)
    args=p.parse_args()
    if min(args.train,args.eval)<4 or args.train%4 or args.eval%4:
        p.error('Sample sizes must be multiples of four')
    xp=np
    device='CPU'
    if args.backend=='cuda':
        import cupy as xp
        device=xp.cuda.runtime.getDeviceProperties(xp.cuda.Device().id)['name']
        if isinstance(device,bytes):
            device=device.decode()
    archive=json.loads((args.frozen/'summary.json').read_text(encoding='utf8'))
    args.out.mkdir(exist_ok=False,parents=True)
    report=dict(version=VERSION,backend=args.backend,device=device,source='synthetic',
                deployed=False,train_cases_per_domain=2*args.train+args.train//4,domains={})
    for name,seed in [('war17',18120),('pop17',18220)]:
        frozen=args.frozen/(name+'.npz')
        baseline=archive['domains'][name]
        if hashlib.sha256(frozen.read_bytes()).hexdigest()!=baseline['sha256']:
            raise ValueError('Frozen weights changed')
        old=fit17.load(xp,MODULES[name],frozen)
        start=time.perf_counter()
        model=train(xp,name,args.train,seed)
        fit17.sync(xp)
        elapsed=time.perf_counter()-start
        path=args.out/(name+'.npz')
        save(xp,model,path)
        host=load(np,name,path)
        model=load(xp,name,path)
        tests={regime:evaluate(xp,name,old,model,host,args.eval,seed+10+i,regime)
               for i,regime in enumerate(('normal','hard','tail'))}
        report['domains'][name]=dict(train_seeds=[seed,seed+1,seed+2],fit_seconds=elapsed,
                                    frozen_sha256=baseline['sha256'],weights=path.name,
                                    sha256=hashlib.sha256(path.read_bytes()).hexdigest(),tests=tests)
    payload=json.dumps(report,allow_nan=False)
    (args.out/'summary.json').write_text(payload+'\n',encoding='utf8')
    print(payload)


if __name__=='__main__':
    main()
