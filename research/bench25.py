"""Repeatable GPU benchmark. Throughputs count independent 240-month paths."""
import json
import time
import numpy as np
if __package__:
    from . import sandbox25 as s
else:
    import sandbox25 as s


def bench(cp,n=1048576,repeats=9):
    if cp.cuda.runtime.memGetInfo()[0]<5*1024**3:
        raise MemoryError('Insufficient free memory for isolated validation')
    sync=cp.cuda.get_current_stream().synchronize
    result=dict(device=cp.cuda.runtime.getDeviceProperties(0)['name'].decode(),
                paired=0,n=n,months=240)
    for months in (1,13,67,240):
        x=s.sample(4097,621+months)
        x[-1]=np.arange(x.shape[1])%41
        run=s.prepare(cp,x,months)
        for policy in range(3):
            gpu=cp.asnumpy(run(policy))
            cpu=s.simulate(x,months,policy)
            np.testing.assert_array_equal(gpu,cpu)
            result['paired']+=x.shape[1]
    x=s.sample(n)
    run=s.prepare(cp,x)
    for policy in range(3):
        run(policy)
        sync()
        times=[]
        for _ in range(repeats):
            t=time.perf_counter()
            y=run(policy)
            sync()
            times.append(time.perf_counter()-t)
        stats=cp.asnumpy(y.mean(axis=1))
        result[str(policy)]=dict(persec=round(n/np.median(times)),
              ms=[round(z*1000,3) for z in times],
              means={s.OUTPUTS[i]:round(float(stats[i]),4) for i in [11,12,13,14,18,19]})
    transfer=[]
    fresh=[]
    for seed in range(repeats):
        start=time.perf_counter()
        x=s.sample(n,seed+803)
        t=time.perf_counter()
        run=s.prepare(cp,x)
        arr=cp.asnumpy(run(2))
        sync()
        end=time.perf_counter()
        transfer.append(end-t)
        fresh.append(end-start)
        np.testing.assert_array_equal(arr[:,:257],s.simulate(x[:,:257]))
        result['paired']+=257
    result.update(transfer_runs=round(n/np.median(transfer)),
                  fresh_runs=round(n/np.median(fresh)),errors=0)
    return result


if __name__=='__main__':
    import cupy as cp
    print(json.dumps(bench(cp)))
