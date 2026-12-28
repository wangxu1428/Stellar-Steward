"""L4 experiment on generated data. No profiles, accounts or private inputs."""
import json
from statistics import median
import time
import numpy as np

if __package__:
    from .month23 import Monthly, link
    from . import warp23
else:
    from month23 import Monthly, link
    import warp23


def bench(cp, n=4096):
    if cp.cuda.runtime.memGetInfo()[0] < 5*1024**3:
        raise RuntimeError('Insufficient free memory')
    rng = np.random.default_rng(23456)
    p, cpu = link.Planner(cp), link.Planner()

    def a(w, cap):
        return rng.integers(0, cap, size=(n, w), dtype=np.int64)

    raw = dict(stock=a(6,900000), net=a(6,45000)-9000, buy=a(5,6000)+1400,
               sell=a(5,1300)+100, cap=a(5,20), jobs=a(3,4), sites=a(2,2),
               yard=a(4,3)*[1,3,35,65], demand=a(3,11000), target=a(1,3))
    x = {k: cp.asarray(v) for k, v in raw.items()}
    graphs = [Monthly(p,range(n),x) for _ in range(3)]
    sync = cp.cuda.get_current_stream().synchronize
    report = {}
    for event in ('settle','target','yard'):
        times = {k: [] for k in ('full','old','shift','fused','rebuild')}
        for i in range(20):
            raw.update(stock=a(6,1800000), net=a(6,45000)-10000,
                       buy=a(5,6000), sell=a(5,1300))
            if event != 'settle':
                raw.update(target=a(1,3), demand=a(3,9000))
            if event == 'yard':
                raw.update(yard=a(4,4)*[1,3,35,65],sites=a(2,2),jobs=a(3,3))
            x = {k: cp.asarray(v) for k, v in raw.items()}
            for k in np.roll(list(times), i%5):
                sync()
                start = time.perf_counter()
                if k == 'full':
                    ref = p.full(x)
                elif k == 'old':
                    graphs[0].update(range(n), x)
                elif k == 'shift':
                    graphs[1].settle(range(n), x, packed=False)
                elif k == 'fused':
                    graphs[2].settle(range(n), x)
                else:
                    fresh = warp23.rebuild(p, x)
                sync()
                if i >= 5:
                    times[k].append(1000*(time.perf_counter()-start))
            for state in [fresh] + [g._state for g in graphs]:
                if not cp.stack([cp.array_equal(state[k], ref[k]) for k in ref]).all():
                    raise ArithmeticError(event)
            if i in (0, 6, 19):
                b = cpu.full(raw)
                for k in ref:
                    np.testing.assert_array_equal(cp.asnumpy(ref[k]), b[k])
        report[event] = dict(ms={k: median(v) for k,v in times.items()},
                             times=times, mode=graphs[2].mode)
    return dict(n=n, device=cp.cuda.runtime.getDeviceProperties(0)['name'].decode(),
                report=report)


if __name__ == '__main__':
    import cupy
    print(json.dumps(bench(cupy), allow_nan=False))
