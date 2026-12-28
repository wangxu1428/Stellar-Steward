"""Exact incremental what-if evaluations for a fixed set of sampled shocks.

A row's index selects its shocks. This is NOT a way to draw fresh futures.
Independent proposals are compared with the same original baseline.
"""
if __package__:
    from . import fast20 as f
else:
    import fast20 as f


class Branches:
    def __init__(self, cp, x, seed):
        n = len(x)
        if (x.shape != (n, 16) or x.dtype != cp.float32 or not n or n % 1024
                or type(seed) is not int or not 0 <= seed < 2**32-2
                or x.device.id != cp.cuda.Device().id or n > 65536 or not cp.isfinite(x).all()):
            raise ValueError("Expected complete batches of finite FP32 opening features")
        self.cp = cp
        self._seed = seed
        self._base = x.copy(order='C')
        self._device = cp.cuda.Device().id
        self._stream = cp.cuda.get_current_stream()
        self._config = f.settings(cp, True)
        _, self._baseline = f.trial(cp,self._base,seed,**self._config)
        self._options = frozenset(f.old.FULL+self._config['opts'])
        self._shocks = []
        for j in (1,2):
            rng = cp.random.RandomState(seed+j)
            cube = cp.empty((3,n,128), dtype=cp.float64)
            for i in range(0,n,1024):
                for k,v in enumerate(f.shocks(rng,1024)):
                    cube[k,i:i+1024] = v.reshape(1024,128)
            self._shocks.append(cube)
        self._stream.synchronize()

    def evaluate(self, x, seed):
        cp = self.cp
        if (type(seed) is not int or seed != self._seed or x.shape != self._base.shape or x.dtype != cp.float32
                or cp.cuda.Device().id != self._device or x.device.id != self._device
                or cp.cuda.get_current_stream().ptr != self._stream.ptr):
            raise ValueError("Create a new baseline for a different experiment")
        if not cp.isfinite(x).all():
            raise ValueError("Nonfinite proposal")
        changed = cp.flatnonzero((x.view(cp.uint32)!=self._base.view(cp.uint32)).any(1))
        n = len(changed)
        if n==len(x):
            return n, f.trial(cp,x,seed,**self._config)[1]
        out = tuple(a.copy() for a in self._baseline)
        if n:
            # CuPy may change reduction order for a short last batch. Repeat a
            # valid index for padding and never scatter padded outputs.
            if n % 1024:
                changed = cp.concatenate((changed,cp.repeat(changed[-1:],1024-n%1024)))
            ordinary = f.s.priors(cp,x[changed],self._options)
        for i in range(0,n,1024):
            ix = changed[i:i+1024]
            opening = x[ix]

            def value(stage,picks):
                vectors=tuple(cp.ascontiguousarray(a[ix]).reshape(-1,1)
                              for a in self._shocks[stage])
                scores=f.s.launch(cp,opening,vectors,128,self._options,picks,None)
                tail=f.lowest(cp,scores,picks,True,128)
                return scores.mean(1),tail.mean(1)

            mean,low = value(0,None)
            picks = cp.stack((ordinary[i:i+1024],mean.argmax(1),low.argmax(1)),axis=1)
            actual,tail = value(1,picks)
            valid = min(n-i,1024)
            for dst,src in zip(out,(picks,actual,tail,mean,low)):
                dst[ix[:valid]] = src[:valid]
        return n,out


def verify(cp):
    """Paired cold and warm tests. Report latency per proposal, not fresh paths/s."""
    from time import perf_counter
    if cp.cuda.runtime.memGetInfo()[0] < 5*1024**3:
        raise RuntimeError('Insufficient spare memory')
    n = 65536
    sync = cp.cuda.get_current_stream().synchronize
    config = f.settings(cp,True)
    rows = []
    for k in range(8):
        seed = 18765 + k*10
        x = f.s.war.war17.sample(cp,n,seed,shift=True)[0]
        alt = f.s.war.war17.sample(cp,n,seed+991,shift=True)[0]
        order = cp.random.RandomState(seed+3).permutation(n)
        sync()
        t = perf_counter()
        cache = Branches(cp,x,seed)
        setup = perf_counter()-t
        try:
            cache.evaluate(x,seed+1)
        except ValueError:
            pass
        else:
            raise AssertionError('Wrong shock stream reused')
        counts = ((0,1,1023,1024,1025,65535,65536) if k==0 else ()) + (655,6554,32768)
        for count in counts:
            y = x.copy()
            ix = order[:count]
            y[ix] = alt[ix]
            times = {}
            for method in (('full','branch') if k%2==0 else ('branch','full')):
                sync()
                t = perf_counter()
                if method=='full':
                    expected = f.trial(cp,y,seed,**config)[1]
                else:
                    seen,out = cache.evaluate(y,seed)
                    if seen!=count:
                        raise ArithmeticError('Unexpected dirty count')
                sync()
                times[method] = perf_counter()-t
            bits = f.s.compare(cp,[a.view(cp.uint64) for a in expected],
                                [a.view(cp.uint64) for a in out])
            if any(bits):
                raise ArithmeticError((seed,count,bits))
            rows.append(dict(seed=seed,changed=count,setup=setup,seconds=times,bits=bits))
            out[0].fill(-1)  # Poison caller-owned output, never the cached baseline.
        del cache
    return dict(device=cp.cuda.runtime.getDeviceProperties(0)['name'].decode(),n=n,
                pool_bytes=cp.get_default_memory_pool().total_bytes(),rows=rows)


if __name__ == '__main__':
    import cupy as cp
    import json
    print(json.dumps(verify(cp),allow_nan=False))
