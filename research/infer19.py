"""Pure synthetic war scoring and paired-training benchmark.

python -B infer19.py   (requires advanced/war17.npz)
FP16/32 are projections of FP64 features and weights, never replacements.
All score variants use the same legal mask and rank-three adapter. Cache scope
is one fixed state batch for scoring and one fixed training seed pair per fit.
"""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
import time
import numpy as np
if __package__:
    from . import preference18 as p,robust18 as r
elif Path(__file__).with_name('preference18.py').is_file():
    import preference18 as p,robust18 as r
else:
    from research import preference18 as p,robust18 as r


def sync(xp):
    if xp is not np:
        xp.cuda.get_current_stream().synchronize()


def measure(xp,call,repeats):
    """One warmup, then synchronized wall-clock median including dispatch."""
    call()
    times=[]
    for _ in range(repeats):
        sync(xp)
        start=time.perf_counter()
        answer=call()
        sync(xp)
        times.append((time.perf_counter()-start)*1000)
    return answer,round(median(times),6)


def original(xp,model,x,params):
    mask=r.legal(xp,'war17',x)
    prior=r.scores(xp,model,x)/8
    mean,std,left,right=params
    h=p.transform(xp,p.features(xp,x),mean,std)
    return xp.where(mask,prior+(h@left)@right,-xp.inf)


def prepare(xp,model,params):
    """One-time preparation for an immutable checkpoint and adapter."""
    _,_,left,right=params
    base=xp.stack([model['a'+str(i)] for i in range(8)],axis=1)/8
    weight=xp.concatenate((base,left@right),axis=0)
    return dict(base=base,left=left,right=right,f64=weight,
                f32=weight.astype(xp.float32),f16=weight.astype(xp.float16))


def encode(xp,x,params):
    mask=r.legal(xp,'war17',x)
    # The eight war heads in robust18 share one opening basis.
    basis=next(r._design(xp,'war17',x))[2][:,0,:]
    h=p.transform(xp,p.features(xp,x),params[0],params[1])
    return xp.concatenate((basis,h),axis=1),mask


def factorized(xp,features,mask,layers):
    k=layers['base'].shape[0]
    prior=features[:,:k]@layers['base']
    delta=(features[:,k:]@layers['left'])@layers['right']
    return xp.where(mask,prior+delta,-xp.inf)


def project(xp,features,mask,weight):
    logits=features.astype(weight.dtype,copy=False)@weight
    return xp.where(mask,logits,weight.dtype.type(-np.inf))


def compare(xp,ref,candidate):
    if (ref.shape!=candidate.shape or not xp.array_equal(xp.isneginf(ref),xp.isneginf(candidate))
            or not xp.isfinite(candidate[xp.isfinite(ref)]).all() or
            not (xp.isfinite(ref)|xp.isneginf(ref)).all() or not xp.isfinite(ref).any(1).all()):
        raise ValueError('Nonfinite score or illegal mask drift')
    finite=xp.isfinite(ref)
    error=xp.abs(ref[finite]-candidate[finite].astype(xp.float64))
    return dict(max_abs=float(error.max()),flips=int((ref.argmax(1)!=candidate.argmax(1)).sum()))


def training(xp,model,states,n=4096,draws=4,steps=12,repeats=3):
    """Two regularization trials on identical paths, labels and RNG seeds."""
    def dataset():
        panels=[p.data(xp,model,n,seed,hard,draws,True)
                for seed,hard in [(19001,False),(19011,True)]]
        return tuple(xp.concatenate(pair) for pair in zip(*panels))
    def trials(fresh):
        cached=None if fresh else dataset()
        return [p.fit(xp,dataset() if fresh else cached,anchor,steps=steps)
                for anchor in (0.,.25)]
    uncached,plain=measure(xp,lambda:trials(True),repeats)
    reused,cached=measure(xp,lambda:trials(False),repeats)
    max_param=max(float(xp.max(xp.abs(u-v))) for a,b in zip(uncached,reused)
                  for u,v in zip(a,b))
    checks=[compare(xp,original(xp,model,states,a),original(xp,model,states,b))
            for a,b in zip(uncached,reused)]
    return reused[-1],dict(rows=2*n,seeds=[19001,19011],draws=draws,steps=steps,
                           anchors=[0.,.25],repeats=repeats,rebuild_ms=plain,cache_ms=cached,
                           max_weight_abs=max_param,max_score_abs=max(c['max_abs'] for c in checks),
                           flips=sum(c['flips'] for c in checks),decisions=len(states)*len(checks))


def inference(xp,model,states,params,repeats=5):
    layers=prepare(xp,model,params)
    rows={}
    # Include feature computation in fresh passes. Reuse is meaningful only
    # with exactly the same states, legality rules and normalization.
    for size in (128,2048,len(states)):
        x=states[:size]
        ref,ms=measure(xp,lambda:original(xp,model,x,params),repeats)
        feat,mask=encode(xp,x,params)
        report={'heads_ms':ms}
        variants={
            'matrix':lambda:factorized(xp,*encode(xp,x,params),layers),
            'merged':lambda:project(xp,*encode(xp,x,params),layers['f64']),
            'fp32':lambda:project(xp,*encode(xp,x,params),layers['f32']),
            'fp16':lambda:project(xp,*encode(xp,x,params),layers['f16']),
            'reuse64':lambda:project(xp,feat,mask,layers['f64'])}
        for name,fn in variants.items():
            candidate,elapsed=measure(xp,fn,repeats)
            report[name]=dict(ms=elapsed,**compare(xp,ref,candidate))
        rows[str(size)]=report
    return dict(repeats=repeats,seeds=[19021,19031],precision_scope='projection_only',
                reference='eight_fp64_heads_plus_factorized_rank3',batches=rows)


def run(cp,path):
    model=r.load(cp,'war17',path)
    # Interleave normal and shifted samples to keep every batch balanced.
    panels=[p.war.war17.sample(cp,16384,seed,shift=hard)[0]
            for seed,hard in [(19021,False),(19031,True)]]
    states=cp.stack(panels,axis=1).reshape(-1,16)
    params,fit=training(cp,model,states)
    data=inference(cp,model,states,params)
    device=cp.cuda.runtime.getDeviceProperties(cp.cuda.Device().id)['name']
    return dict(device=device.decode() if isinstance(device,bytes) else str(device),
                source='synthetic',deployed=False,cupy=cp.__version__,
                frozen_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),warmup=1,
                clock='stream-synchronized median wall ms',training=fit,inference=data)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frozen',type=Path,default=Path('advanced/war17.npz'))
    args=parser.parse_args()
    import cupy as cp
    payload=json.dumps(run(cp,args.frozen),allow_nan=False,separators=(',',':'))
    if len(payload.encode())>=4000:
        raise ValueError('Report too large')
    print(payload)
