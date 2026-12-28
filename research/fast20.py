"""Bounded, paired campaign experiment. Same FP64 operations and shocks as campaign19."""
from functools import lru_cache
from time import perf_counter
from statistics import median
import numpy as np
if __package__:
    from . import campaign19 as old
else:
    import campaign19 as old

s = old.engine


def network():
    """Bitonic compare-exchange stages on 4 registers per lane, 32 lanes."""
    for k in (2, 4, 8, 16, 32, 64, 128):
        stride = k // 2
        while stride:
            yield k, stride
            stride //= 2


def tail_source(width, skip):
    if width not in (3, 8) or (skip and width != 3):
        raise ValueError("Expected three chosen or eight training actions")
    code = [f"""
extern "C" __global__ void lowest(const double *x, const long long *pick,
                                  double *out, unsigned count) {{
    constexpr unsigned W={width};
    const unsigned tid=blockIdx.x*blockDim.x+threadIdx.x;
    const unsigned lane=threadIdx.x&31, row=tid/(32*W), col=(tid/32)%W;
    if(row>=count) return;
    const long long *ids=pick+3ULL*row;
    """]
    if skip:
        code.append("""
    if ((col && ids[col]==ids[0]) || (col==2 && ids[1]==ids[2])) return;
    """)
    for i in range(4):
        code.append(f"double v{i}=x[(128ULL*row+lane+{32*i})*W+col];")
    for k, stride in network():
        code.append("{")
        for i in range(4):
            if stride < 32:
                code.append(f"double b{i}=__shfl_xor_sync(0xffffffff,v{i},{stride});")
                # For ascending groups the lower lane takes the minimum.
                code.append(f"v{i}=(((lane+{i*32})&{k})!=0)==((lane&{stride})!=0)"
                            f"?fmin(v{i},b{i}):fmax(v{i},b{i});")
            elif not (i*32 & stride):
                j = i ^ (stride//32)
                low, high = ('fmax','fmin') if (i*32 & k) else ('fmin','fmax')
                code.append(f"double b{i}=v{i};v{i}={low}(v{i},v{j});v{j}={high}(b{i},v{j});")
        code.append("}")
    code.append("if(lane<12){unsigned long long base=(12ULL*row+lane)*W;out[base+col]=v0;")
    if skip:
        code.append("""
        if(col==0 && ids[0]==ids[1]) out[base+1]=v0;
        if(col!=2 && ids[col]==ids[2]) out[base+2]=v0;
        """)
    return '\n'.join(code+["}}"])


@lru_cache(maxsize=8)
def tail_kernel(cp, width, skip):
    return cp.RawKernel(tail_source(width, skip), 'lowest', options=('--fmad=false',))


def lowest(cp, scores, picks, skip, threads):
    n, draws, width = scores.shape
    if (draws != 128 or not n or n >= 2**24 or width not in (3, 8)
            or scores.dtype != cp.float64 or not scores.flags.c_contiguous
            or threads not in (32, 64, 128, 256)):
        raise ValueError("Invalid campaign batch")
    if width == 3:
        if (picks is None or picks.shape != (n, 3) or picks.dtype != cp.int64
                or not picks.flags.c_contiguous):
            raise ValueError("Missing decision routing")
    else:
        picks = None
    out = cp.empty((n, 12, width), dtype=cp.float64)
    # A valid device pointer is required even for the compile-time unused argument.
    tail_kernel(cp, width, skip and width == 3)(
        ((n*width*32+threads-1)//threads,), (threads,),
        (scores, scores if picks is None else picks, out, np.uint32(n)))
    return out


def shocks(rng, n):
    return tuple(rng.uniform(a, b, (n*128, 1))
                 for a,b in ((.73,1.31),(.68,1.42),(.70,1.16)))


DEFAULT = ('cap','repair','short')


def trial(cp, x, seed, *, mode='skip', threads=128, batch=1024, overlap=False, opts=DEFAULT,
          producer=None):
    if mode == 'control':
        return s.trial(cp,x,seed,old.FULL)
    if (mode not in ('both','train','test','skip','none') or batch!=1024
            or not len(x) or len(x)%batch or
            set(opts)-{'cap','repair','short','unroll','inv2','wide','compact'}):
        raise ValueError('Incomplete experiment')
    options = frozenset(old.FULL + tuple(opts))
    rng = [cp.random.RandomState(seed+i) for i in (1,2)]
    stream = cp.cuda.get_current_stream()
    prep = stream
    if overlap:
        prep = producer if producer is not None else cp.cuda.Stream(non_blocking=True)
    stream.synchronize()
    start = perf_counter()
    ordinary = s.priors(cp,x,options)
    def generate():
        with prep:
            pair = [shocks(r,batch) for r in rng]
            return pair, prep.record() if overlap else None
    def score(opening, shock, picks):
        scores = s.launch(cp,opening,shock,128,options,picks,None)
        active = mode in ('both','skip') or mode == ('train' if picks is None else 'test')
        tail = (lowest(cp,scores,picks,mode=='skip',threads) if active else
                cp.sort(scores,axis=1)[:,:12,:])
        return scores.mean(1),tail.mean(1)
    results = []
    # Retain inputs until their consumer finishes before recycling a slot.
    pending = [None,None]
    next_pair = generate()
    for i in range(0,len(x),batch):
        pair,ready = next_pair
        slot = (i//batch)%2
        if overlap:
            stream.wait_event(ready)
            if i+batch < len(x):
                prev = pending[1-slot]
                if prev:
                    prep.wait_event(prev[1])
                    pending[1-slot] = None
                next_pair = generate()
        opening = x[i:i+batch]
        mean,low = score(opening,pair[0],None)
        picks = cp.stack((ordinary[i:i+batch],mean.argmax(1),low.argmax(1)),axis=1)
        actual,tail = score(opening,pair[1],picks)
        results.append((picks,actual,tail,mean,low))
        if overlap:
            pending[slot] = (pair,stream.record())
        elif i+batch<len(x):
            next_pair = generate()
    saved = tuple(cp.concatenate(v) for v in zip(*results))
    stream.synchronize()
    return perf_counter()-start,saved


def check_sort(cp):
    """Exercise ties, illegal scores and every triple of choices on the device."""
    import itertools
    picks=cp.asarray(list(itertools.product(range(8),repeat=3)),dtype=cp.int64)
    scores=cp.asarray(np.random.default_rng(20).integers(-5,6,(512,128,8)),dtype=cp.float64)
    scores[::2,:,2]=-cp.inf
    scores[1,:,0]=cp.arange(128)
    scores[2,:,3]=cp.arange(127,-1,-1)
    for routed in (False,True):
        table=cp.take_along_axis(scores,picks[:,None,:],axis=2) if routed else scores
        expected=cp.sort(table,axis=1)[:,:12,:]
        for size in (32,64,128,256):
            got=lowest(cp,table,picks if routed else None,routed,size)
            if not cp.array_equal(got,expected):
                raise ArithmeticError("Tail routing changed the sorted multiset")


def settings(cp,boost):
    """One producer per campaign, so CuPy can reuse that stream's pool."""
    if not boost:
        return {}
    return dict(producer=cp.cuda.Stream(non_blocking=True),overlap=True,opts=DEFAULT+('inv2',))


def run(cp,seed=18765,**config):
    x=s.war.war17.sample(cp,65536,seed,shift=True)[0]
    elapsed,results=trial(cp,x,seed,**config)
    return dict(seed=seed,paths=len(x)*256,seconds=elapsed,policies=old.summarize(cp,results))


def verify(cp,rounds=8,continuous=12,boost=False):
    if not 2<=rounds<=32 or rounds%2 or not 1<=continuous<=36:
        raise ValueError("Expected bounded, balanced pairs")
    if cp.cuda.runtime.memGetInfo()[0]<5*1024**3:
        raise RuntimeError("Insufficient spare memory")
    check_sort(cp)
    config=settings(cp,boost)
    warm=s.war.war17.sample(cp,4096,19802,shift=True)[0]
    variants={'reference':lambda a,seed:s.trial(cp,a,seed,old.FULL),
              'candidate':lambda a,seed:trial(cp,a,seed,**config)}
    for fn in variants.values():
        fn(warm,19802)
    pairs=[]
    for i in range(rounds):
        seed=18765+10*i
        x=s.war.war17.sample(cp,65536,seed,shift=True)[0]
        elapsed={}
        data={}
        for label in list(variants)[::1 if i%2==0 else -1]:
            elapsed[label],data[label]=variants[label](x,seed)
        a,b=data['reference'],data['candidate']
        diff=s.compare(cp,a,b)
        bits=s.compare(cp,[t.view(cp.uint64) for t in a],[t.view(cp.uint64) for t in b])
        if any(diff) or any(bits):
            raise ArithmeticError((seed,diff,bits))
        pairs.append(dict(seed=seed,seconds=elapsed,diff=diff,bits=bits,
                          policies=old.summarize(cp,b)))
    rates={k:65536*256/median(r['seconds'][k] for r in pairs) for k in variants}
    cp.cuda.get_current_stream().synchronize()
    t=perf_counter()
    steady=[run(cp,18765+10*i,**config) for i in range(continuous)]
    cp.cuda.get_current_stream().synchronize()
    seconds=perf_counter()-t
    return dict(rows=pairs,boost=boost,median_paths_s=rates,device=cp.cuda.runtime.getDeviceProperties(0)['name'].decode(),
                cupy=cp.__version__,pool_bytes=cp.get_default_memory_pool().total_bytes(),
                continuous=dict(seconds=seconds,runs=steady,paths_s=continuous*65536*256/seconds))


if __name__=='__main__':
    import argparse
    import json
    import cupy as cp
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    parser.add_argument('--boost',action='store_true',help='Also overlap shocks and use corrected division')
    parser.add_argument('--continuous',type=int,default=12)
    args=parser.parse_args()
    result=(verify(cp,continuous=args.continuous,boost=args.boost)
            if args.verify else run(cp,**settings(cp,args.boost)))
    print(json.dumps(result,allow_nan=False))
