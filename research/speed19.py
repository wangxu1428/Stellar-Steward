"""Controlled ablations of the 18-month campaign. No private assets.

The path count includes training and evaluation shocks, not individual arms.
Holdout sparsity is exact because choices are made before test shocks.
"""
from functools import lru_cache
from time import perf_counter
import json
import numpy as np
if __package__:
    from . import fused18, warstress18 as war
else:
    import fused18, warstress18 as war

OPTIONS={'selected','dedup','coalesce','division','thin','slab','short','prior','partition','compact'}
OPTIONS.update(('precompute','specialize','hotcold','wide','lossless','fma','unroll'))
OPTIONS.update(('cap','repair','inv2'))


def source(options,selected=False):
    if set(options)-OPTIONS:
        raise ValueError('Unknown ablation')
    s=fused18.SOURCE
    def replace(old,new):
        nonlocal s
        if old not in s:
            raise ValueError('Stale CUDA source')
        s=s.replace(old,new)
    if 'short' in options:
        replace('unroll 3','unroll 1')
    if 'unroll' in options:
        replace('unroll 3','unroll 6')
    if 'thin' in options:
        # The source is float32. Keep all subsequent arithmetic in FP64.
        replace('const double *x','const float *x')
        replace('const double *p=x','const float *p=x')
    if 'division' in options:
        replace('paid/fmax(.01,bill)','(paid==bill && bill>=.01 ? 1. : paid/fmax(.01,bill))')
        replace('used/fmax(.01,material)','(used==material && material>=.01 ? 1. : used/fmax(.01,material))')
        replace('q2=(m<15 ?', 'q2=(yard!=0. && m<15 ?')
    width=3 if selected else 8
    if selected:
        replace('double *out,unsigned n','const long long *pick,double *out,unsigned n')
        replace('unsigned a=blockIdx.y;', '''unsigned slot=blockIdx.y;
    const long long *ids=pick+3ULL*(i/draws);
    unsigned a=ids[slot];''')
        if 'dedup' in options:
            replace('unsigned a=ids[slot];','''unsigned a=ids[slot];
    if ((slot>0 && ids[0]==a) || (slot==2 && ids[1]==a)) return;''')
    col='slot' if selected else 'a'
    layout=f'{col}*(unsigned long long)n+i' if 'coalesce' in options else f'{width}ULL*i+{col}'
    replace('8ULL*i+a',layout)
    if 'lossless' in options:
        # Positive bounded stocks that cover the entire reserve need no
        # shortage subtraction. Exact zero on both branches at break-even.
        replace('fmax(0.,1.-stock/184.)','(stock>=184. ? 0. : 1.-stock/184.)')
        replace('fmax(0.,1.-cash/fmax(1.,maint*6.))',
                '(cash>=fmax(1.,maint*6.) ? 0. : 1.-cash/fmax(1.,maint*6.))')
    if selected:
        replace('unsigned a=ids[slot];','unsigned a=ids[slot]; if(ids[slot]<0 || ids[slot]>7) {out['+layout+']=__longlong_as_double(0xfff0000000000000ULL); return;}')
    if 'cap' in options:
        # A power-of-two bound leaves ample slack above 92 * capacity.
        replace('fmin(stock/92.,capacity)',
                '(stock>=capacity*128. ? capacity : fmin(stock/92.,capacity))')
    if 'repair' in options:
        # The multipliers are exact binary shifts for the bounded inventory.
        replace('stock-=fixed*4.;','stock=__fma_rn(-4.,fixed,stock);')
        replace('cash-=fixed*2.;','cash=__fma_rn(-2.,fixed,cash);')
    if 'inv2' in options:
        # Invariant divisor. Two residual corrections, with explicit rounding
        # only here. Keep hardware division outside normal campaign magnitudes.
        replace('double stock=alloy',
                'const double d=1.+.08*dist*commit, r=__drcp_rn(d); double stock=alloy')
        replace('double effective=','double num=')
        replace('/(1.+.08*dist*commit);','''; double effective;
        if (d>=1. && d<=2. && num>=0x1p-500 && num<=0x1p500) {
            double q=num*r;
            q=__fma_rn(__fma_rn(-q,d,num),r,q);
            effective=__fma_rn(__fma_rn(-q,d,num),r,q);
        } else effective=num/d;''')
    if 'specialize' in options and not selected:
        replace('extern "C" __global__ void campaign(', 'template<int action> __device__ __forceinline__ void act(')
        replace('unsigned a=blockIdx.y;', 'constexpr unsigned a=action;')
        s+='''extern "C" __global__ void campaign(const '''+('float' if 'thin' in options else 'double')+'''*x,
        const double *p,const double *a,const double *s,double *o,unsigned n,unsigned d) {
        switch(blockIdx.y){''' + ''.join(
            f'case {i}: act<{i}>(x,p,a,s,o,n,d); break;' for i in range(8))+'}}'
    return s


@lru_cache(maxsize=32)
def kernel(cp,options,selected):
    return cp.RawKernel(source(options,selected),'campaign',options=('--fmad=true' if 'fma' in options else '--fmad=false',))


def launch(cp,x,shocks,draws,options,pick=None,buffer=None):
    selected=pick is not None
    n=len(x)*draws
    w=3 if selected else 8
    if 'thin' in options and x.dtype!=cp.float32:
        raise ValueError('Narrow input requires original FP32 observations')
    if (x.ndim!=2 or x.shape[1]!=16 or not 0<n<2**32 or len(shocks)!=3 or
            any(a.shape!=(n,1) or a.dtype!=cp.float64 or not a.flags.c_contiguous for a in shocks)):
        raise ValueError('Invalid features or shock vectors')
    if selected and (pick.shape!=(len(x),3) or pick.dtype!=cp.int64 or not pick.flags.c_contiguous):
        raise ValueError('Invalid internal policy indices')
    features=cp.ascontiguousarray(x,dtype=cp.float32 if 'thin' in options else cp.float64)
    if buffer is not None and (buffer.size<n*w or buffer.dtype!=cp.float64 or not buffer.flags.c_contiguous):
        raise ValueError('Bad workspace')
    out=cp.empty(n*w,dtype=cp.float64) if buffer is None else buffer[:n*w]
    args=(features,*shocks)+((pick,) if selected else ())+(out,np.uint32(n),np.uint32(draws))
    block=64 if 'compact' in options else (256 if 'wide' in options else 128)
    kernel(cp,tuple(sorted(options)),selected)(((n+block-1)//block,w),(block,),args)
    table=out.reshape(w,len(x),draws).transpose(1,2,0) if 'coalesce' in options else out.reshape(len(x),draws,w)
    if selected and 'dedup' in options:
        # Consumers see the first matching column, not an unevaluated duplicate.
        mapping=(pick[:,:,None]==pick[:,None,:]).argmax(2)
        return cp.take_along_axis(table,mapping[:,None,:],axis=2)
    return table


def values(cp,x,draws,rng,options,picks,buffer):
    size=(len(x)*draws,1)
    shock=tuple(rng.uniform(a,b,size) for a,b in ((.73,1.31),(.68,1.42),(.70,1.16)))
    selected=picks if 'selected' in options else None
    scores=launch(cp,x,shock,draws,options,selected,buffer)
    k=max(1,draws//10)
    if 'partition' in options:
        tail=cp.sort(cp.partition(scores,k-1,axis=1)[:,:k,:],axis=1)
    else:
        tail=cp.sort(scores,axis=1)[:,:k,:]
    mean,low=scores.mean(1),tail.mean(1)
    if picks is not None and selected is None:
        ix=cp.arange(len(x))[:,None]
        return mean[ix,picks],low[ix,picks]
    return mean,low


def priors(cp,x,options):
    costs=None
    for scenario in war.BELIEFS:
        shocks=tuple(cp.full((len(x),1),v,dtype=cp.float64) for v in scenario)
        score=launch(cp,x,shocks,1,options)[:,0,:]
        costs=score if costs is None else costs+score
    return costs.argmax(1)


def trial(cp,x,seed,options,draws=128,batch=1024,prior=None):
    options=frozenset(options)
    if len(x)%batch or not options<=OPTIONS or ('dedup' in options and 'selected' not in options):
        raise ValueError('Bad trial')
    train,test=(cp.random.RandomState(seed+i) for i in (1,2))
    stream=cp.cuda.get_current_stream()
    stream.synchronize()
    start=perf_counter()
    if 'prior' in options:
        if prior is None or not cp.array_equal(prior[0],x):
            raise ValueError('Cache key mismatch')
        ordinary=prior[1]
    elif 'hotcold' in options:
        # Row cache preserves ordering. Always recompute changed observations.
        miss=cp.flatnonzero((x!=prior[0]).any(1))
        ordinary=prior[1].copy()
        if len(miss):
            ordinary[miss]=priors(cp,x[miss],options)
    elif 'precompute' in options:
        ordinary=priors(cp,x,options)
    else:
        ordinary=war.plan(cp,x)
    buffer=cp.empty(batch*draws*8,dtype=cp.float64) if 'slab' in options else None
    results=[]
    for i in range(0,len(x),batch):
        opening=x[i:i+batch]
        mean,tail=values(cp,opening,draws,train,options,None,buffer)
        picks=cp.stack((ordinary[i:i+batch],mean.argmax(1),tail.argmax(1)),axis=1)
        actual,low=values(cp,opening,draws,test,options,picks,buffer)
        results.append((picks,actual,low,mean,tail))
    saved=tuple(cp.concatenate(v) for v in zip(*results))
    stream.synchronize()
    return perf_counter()-start,saved


def compare(cp,a,b):
    if len(a)!=len(b) or any(x.shape!=y.shape for x,y in zip(a,b)):
        raise ValueError('Lost observations')
    return [int(cp.count_nonzero(x!=y)) for x,y in zip(a,b)]


def bench(cp,n=65536,repeat=3,seed=18765,phase=2):
    if phase not in (1,2) or repeat<1 or n<1024 or n%1024:
        raise ValueError('Expected complete 1024-row ablation batches')
    free,total=cp.cuda.runtime.memGetInfo()
    if free<5*1024**3:
        raise RuntimeError('Insufficient unused memory')
    x=war.war17.sample(cp,n,seed,shift=True)[0]
    prior=(x.copy(),war.plan(cp,x))
    cold=(x.copy(),prior[1].copy())
    cold[0][::4,0]+=1
    cold[1][::4]=-1
    winner=('precompute','selected','dedup','division')
    configs={'control':(),**{k:(k,) for k in ('precompute','specialize','hotcold','wide','lossless','fma','unroll')},
             'stack':winner,'stack_spec':winner+('specialize',),
             'stack_reserve':winner+('lossless',),'stack_both':winner+('specialize','lossless')}
    if phase==1:
        configs={'control':(),**{k:(k,) for k in ('coalesce','compact','division','partition',
                  'prior','selected','short','slab','thin')},'unique':('selected','dedup'),
                 'stack':('selected','division','slab','thin'),
                 'hot':('selected','division','slab','thin','prior')}
    records={}
    expected=trial(cp,x,seed,())[1]
    for key,options in configs.items():
        # Compile each branch with the same sample shapes before measuring.
        test_prior=cold if key=='hotcold' else prior
        trial(cp,x[:1024],seed,options,prior=tuple(a[:1024] for a in test_prior))
        records[key]=dict(seconds=[],differences=[0]*5)
    for r in range(repeat):
        for key in (list(configs) if r%2==0 else list(reversed(configs))):
            elapsed,got=trial(cp,x,seed,configs[key],prior=cold if key=='hotcold' else prior)
            row=records[key]
            row['seconds'].append(round(elapsed,6))
            row['differences']=[a+b for a,b in zip(row['differences'],compare(cp,expected,got))]
    for key,v in records.items():
        v['paths_s']=round(n*256/np.median(v['seconds']))
    return dict(device=cp.cuda.runtime.getDeviceProperties(0)['name'].decode(),seed=seed,
                n=n,paths=n*256,repeat=repeat,records=records,allocator_bytes=cp.get_default_memory_pool().total_bytes())


if __name__=='__main__':
    import argparse
    import cupy as cp
    parser=argparse.ArgumentParser()
    parser.add_argument('--phase',type=int,choices=(1,2),default=2)
    print(json.dumps(bench(cp,phase=parser.parse_args().phase),allow_nan=False))
