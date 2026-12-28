"""L4, full NumPy and full/incremental CuPy parity on synthetic portfolios."""
import json
import time
import numpy as np
if __package__:
    from . import linked22 as link
else:
    import linked22 as link
from statistics import median


def verify(cp, n=4096):
    if cp.cuda.runtime.memGetInfo()[0]<5*1024**3: raise RuntimeError('Insufficient free memory')
    r=np.random.default_rng(22037)
    def draw(w,high):return r.integers(0,high,size=(n,w),dtype=np.int64)
    raw=dict(stock=draw(6,900000),net=draw(6,45000)-9000,buy=draw(5,6000)+1400,sell=draw(5,1300)+100,cap=draw(5,20),jobs=draw(3,4),sites=draw(2,2),yard=draw(4,3)*[1,3,35,65],demand=draw(3,11000),target=draw(1,3))
    p=link.Planner(cp)
    x={k:cp.asarray(a) for k,a in raw.items()}
    def sync():cp.cuda.get_current_stream().synchronize()
    ids=range(n)
    cache=link.Cache(p,ids,x)
    original=link.Planner().full(raw)
    for k,y in cache._state.items():np.testing.assert_array_equal(cp.asnumpy(y),original[k])
    report={}
    for case,keys,count in [
        ('none',(),0),
        ('alloy',('buy','sell'),n),
        ('supply',('stock','net'),410),
        ('labor',('jobs','sites'),410),
        ('global_war',('demand','target'),n),
        ('war',('demand','target'),410),
        ('yard',('yard',),410),
        ('dense',tuple(raw),n)
    ]:
        other=dict(x)
        for name in keys:
            val=other[name].copy()
            if case=='alloy':val[:count,3]+=1000
            else:val[:count]=cp.roll(val,1,axis=0)[:count]
            other[name]=val
        times={'full':[],'delta':[]}
        for i in range(10):
            proposal=other if i%2==0 else x
            for fn in list(times)[::1 if i%2==0 else -1]:
                sync()
                start=time.perf_counter()
                if fn=='full':a=p.full(proposal)
                else:cnt=cache.update(ids,proposal)
                sync()
                if i>=2:times[fn].append(time.perf_counter()-start)
            if not cp.stack([cp.array_equal(a[k],cache._state[k]) for k in a]).all():raise ArithmeticError(case)
            if i==0:
                host=link.Planner().full({k:cp.asnumpy(v) for k,v in proposal.items()})
                for key,v in a.items():np.testing.assert_array_equal(cp.asnumpy(v),host[key])
        report[case]=dict(med=[median(v) for v in times.values()],hits=cnt,times=times,mode=cache.mode)
    return dict(device=cp.cuda.runtime.getDeviceProperties(0)['name'].decode(),pool=cp.get_default_memory_pool().total_bytes(),n=n,report=report)


if __name__=='__main__':
    import cupy as cp
    print(json.dumps(verify(cp),allow_nan=False))
