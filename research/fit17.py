"""Offline multi-action utility regression on device-native synthetic batches.

python -B -m research.fit17 --backend cuda --out run17
python -B fit17.py --backend cpu --domains tech17 build17 --out run17_cpu

Each module defines DOMAIN, NAMES and sample(xp,n,seed,shift=False).
Only the input features and legal mask enter prediction. Utilities and the
baseline index are scoring labels. These models never execute game orders.
"""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import time

if __name__=='__main__':
    for var in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):
        os.environ[var]='1'
import numpy as np

DOMAINS=('tech17','build17','pop17','ships17','war17')
KEYS=('mean','std','w1','b1','w2','b2','w3','b3')


def sample(module,xp,n,seed,shift=False):
    names=module.NAMES
    if (not isinstance(module.DOMAIN,str) or not module.DOMAIN or not isinstance(names,tuple)
            or len(names)<2 or not all(isinstance(s,str) and s for s in names)
            or len(set(names))!=len(names) or n<=0):
        raise ValueError('Invalid domain or action order')
    x,y,b=module.sample(xp,n,seed,shift=shift)
    if (not all(isinstance(v,xp.ndarray) for v in (x,y,b)) or x.ndim!=2 or x.shape[0]!=n
            or not x.shape[1] or y.shape!=(n,len(names)) or b.shape!=(n,)
            or b.dtype.kind not in 'iu' or x.dtype.kind not in 'fiu' or y.dtype.kind not in 'fiu'):
        raise ValueError('Bad sample dimensions, type or backend')
    x=x.astype(xp.float32,copy=False)
    y=y.astype(xp.float64,copy=False)
    if (not xp.isfinite(x).all() or xp.isnan(y).any() or xp.isposinf(y).any()
            or (b<0).any() or (b>=len(names)).any()
            or not xp.isfinite(y[xp.arange(n),b]).all()):
        raise ValueError('Nonfinite features or utility, or illegal baseline')
    return x,y,b


def _forward(xp,p,x):
    h1=xp.maximum(0,x@p['w1']+p['b1'])
    h2=xp.maximum(0,h1@p['w2']+p['b2'])
    return h1,h2,h2@p['w3']+p['b3']


def fit(xp,data,*,seed,epochs,batch):
    """Fit relative within-row utilities with a two-layer MLP and Adam."""
    if epochs<1 or batch<1:
        raise ValueError('Need positive epochs and batch size')
    x,y,_=data
    n,d=x.shape
    rng=xp.random.RandomState(seed)
    mean=x.mean(0,dtype=xp.float64).astype(xp.float32)
    std=x.std(0,dtype=xp.float64).astype(xp.float32)
    constant=std<1e-6
    std=xp.where(constant,xp.float32(1),std)
    z=(x-mean)/std
    valid=xp.isfinite(y)
    low=xp.where(valid,y,xp.inf).min(1,keepdims=True)
    span=y.max(1,keepdims=True)-low
    target=((xp.where(valid,y,low)-low)/xp.where(span>0,span,1)).astype(xp.float32)
    # No training signal on rows with only one valid score or exact ties.
    mask=(valid & (span>0)).astype(xp.float32)
    p={}
    for i,(a,b) in enumerate(((d,64),(64,32),(32,y.shape[1])),1):
        p[f'w{i}']=rng.normal(0,(2/a)**.5,size=(a,b)).astype(xp.float32)
        p[f'b{i}']=xp.zeros(b,dtype=xp.float32)
    # A previously constant feature varying in a shifted test must not
    # activate arbitrary initialization weights unseen during training.
    p['w1']*=~constant[:,None]
    m={k:xp.zeros_like(v) for k,v in p.items()}
    v={k:xp.zeros_like(zero) for k,zero in m.items()}
    step=0
    for _ in range(epochs):
        order=rng.permutation(n)
        for start in range(0,n,batch):
            idx=order[start:start+batch]
            a=z[idx]
            h1,h2,pred=_forward(xp,p,a)
            delta=(pred-target[idx])*mask[idx]/len(idx)
            d2=(delta@p['w3'].T)*(h2>0)
            d1=(d2@p['w2'].T)*(h1>0)
            grad=dict(w3=h2.T@delta,b3=delta.sum(0),w2=h1.T@d2,b2=d2.sum(0),
                      w1=a.T@d1,b1=d1.sum(0))
            step+=1
            rate=.003*(1-.999**step)**.5/(1-.9**step)
            for k,g in grad.items():
                m[k]=.9*m[k]+.1*g
                v[k]=.999*v[k]+.001*g*g
                p[k]-=rate*m[k]/(xp.sqrt(v[k])+1e-8)
    return dict(mean=mean,std=std,**p)


def predict(xp,model,x,legal):
    if (x.ndim!=2 or x.shape[1]!=len(model['mean']) or legal.dtype.kind!='b'
            or legal.shape!=(len(x),len(model['b3'])) or not legal.any(1).all()):
        raise ValueError('Missing legal action or changed feature width')
    _,_,u=_forward(xp,model,(x-model['mean'])/model['std'])
    if not xp.isfinite(u).all():
        raise ValueError('Nonfinite score')
    return xp.where(legal,u,-xp.inf).argmax(1)


def score(xp,model,data):
    x,y,b=data
    chosen=predict(xp,model,x,xp.isfinite(y))
    ix=xp.arange(len(x))
    learned=y[ix,chosen]
    base=y[ix,b]
    best=y.max(1)
    gain=learned-base
    return dict(cases=len(x),baseline=float(base.mean()),learned=float(learned.mean()),
                oracle=float(best.mean()),gain=float(gain.mean()),
                regret=float((best-learned).mean()),baseline_regret=float((best-base).mean()),
                optimal_rate=float((learned==best).mean()),baseline_optimal_rate=float((base==best).mean()),
                wins=int((gain>0).sum()),ties=int((gain==0).sum()),losses=int((gain<0).sum()))


def save(xp,model,module,path):
    host={k:v if xp is np else xp.asnumpy(v) for k,v in model.items()}
    with Path(path).open('xb') as file:
        np.savez(file,domain=module.DOMAIN,names=module.NAMES,**host)


def load(xp,module,path):
    with np.load(path,allow_pickle=False) as src:
        if (src['domain'].item()!=module.DOMAIN or tuple(src['names'])!=module.NAMES
                or set(src.files)!=set(KEYS)|{'domain','names'}):
            raise ValueError('Model schema or action order changed')
        host={k:src[k] for k in KEYS}
    widths=(host['mean'].size,64,32,len(module.NAMES))
    shapes=dict(mean=(widths[0],),std=(widths[0],))
    for i,(a,b) in enumerate(zip(widths,widths[1:]),1):
        shapes[f'w{i}']=(a,b)
        shapes[f'b{i}']=(b,)
    if (any(v.shape!=shapes[k] or v.dtype!=np.float32 or not np.isfinite(v).all()
            for k,v in host.items()) or (host['std']<=0).any()):
        raise ValueError('Invalid weights')
    return {k:xp.asarray(v) for k,v in host.items()}


def sync(xp):
    if xp is not np:
        xp.cuda.get_current_stream().synchronize()


def run(name,xp,args):
    module=importlib.import_module((__package__+'.' if __package__ else '')+name)
    seed=args.seed+10*DOMAINS.index(name)
    begin=time.perf_counter()
    train=sample(module,xp,args.train,seed)
    sync(xp)
    ready=time.perf_counter()
    p=fit(xp,train,seed=seed+1,epochs=args.epochs,batch=args.batch)
    sync(xp)
    done=time.perf_counter()
    path=args.out/(name+'.npz')
    save(xp,p,module,path)
    restored=load(xp,module,path)
    if not all(xp.array_equal(restored[k],p[k]) for k in KEYS):
        raise ValueError('Changed weights on reload')
    result=dict(domain=module.DOMAIN,actions=module.NAMES,features=train[0].shape[1],
                train_seed=seed,fit_seed=seed+1,eval_seed=seed+2,shift_seed=seed+3,
                generation_seconds=ready-begin,fit_seconds=done-ready,
                weights=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    del train,p
    for tag,offset in (('holdout',2),('shift',3)):
        data=sample(module,xp,args.eval,seed+offset,shift=(tag=='shift'))
        result[tag]=score(xp,restored,data)
    result['regression']=any(result[k]['gain']<0 for k in ('holdout','shift'))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--backend',choices=('cpu','cuda'),default='cuda')
    parser.add_argument('--domains',nargs='+',choices=DOMAINS,default=DOMAINS)
    parser.add_argument('--train',type=int,default=65536)
    parser.add_argument('--eval',type=int,default=16384)
    parser.add_argument('--epochs',type=int,default=12)
    parser.add_argument('--batch',type=int,default=2048)
    parser.add_argument('--seed',type=int,default=17046)
    args=parser.parse_args()
    if (min(args.train,args.eval,args.epochs,args.batch)<1 or len(set(args.domains))!=len(args.domains)
            or not 0<=args.seed<2**32-50):
        parser.error('Need positive sizes, distinct domains and a valid seed')
    xp=np
    device='CPU'
    if args.backend=='cuda':
        import cupy as xp
        device=xp.cuda.runtime.getDeviceProperties(xp.cuda.Device().id)['name']
        if isinstance(device,bytes):
            device=device.decode()
    args.out.mkdir(parents=True,exist_ok=False)
    report=dict(backend=args.backend,device=device,library=xp.__version__,source='synthetic',
                deployed=False,train=args.train,eval=args.eval,epochs=args.epochs,batch=args.batch,
                seed=args.seed,domains={})
    for name in args.domains:
        report['domains'][name]=run(name,xp,args)
    payload=json.dumps(report,allow_nan=False)
    (args.out/'summary.json').write_text(payload+'\n',encoding='utf8')
    print(payload)


if __name__=='__main__':
    main()
