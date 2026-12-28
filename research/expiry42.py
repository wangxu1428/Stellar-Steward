"""Discriminate repeat-key timing hypotheses. All arrays are synthetic.

k days after the first application, reapply the same positive-duration key.
Wait t days, observe its magnitude. A zero wait is after the event returns.
"""
from collections import Counter
import json
from time import perf_counter


def counts(n):
    """Independent CPU counts by intervals, without an n^4 table."""
    if type(n) is not int or n<1:
        raise ValueError('positive horizon required')
    result=Counter()
    for k in range(n):
        for a in range(1,n+1):
            old=max(a-k,0)
            for b in range(1,n+1):
                length=max(old,b)
                result['active']+=length
                result['last_only']+=length-b
                result['ignore_if_active']+=(length-old if old else 0)
                result['add_stacks']+=min(old,b)
                result['add_durations']+=min(n,old+b)-length
                result['inclusive_expiry']+=int(length<n)
    return dict(result)


def direct(n):
    """Scalar state transitions for small test horizons."""
    from .timing42 import Budget
    result=Counter()
    for k in range(n):
        for a in range(1,n+1):
            for b in range(1,n+1):
                model=Budget({'x':1})
                model.change('x',a)
                for _ in range(k):
                    model.tick()
                model.change('x',b)
                model.flush()
                for t in range(n):
                    actual=int(model.visible)
                    result['active']+=actual
                    result['last_only']+=int(actual!=(t<b))
                    result['ignore_if_active']+=int(actual!=(k+t<a if k<a else t<b))
                    result['add_stacks']+=int(actual!=int(k+t<a)+int(t<b))
                    result['add_durations']+=int(actual!=(t<max(0,a-k)+b))
                    result['inclusive_expiry']+=int(actual!=(k+t<=a or t<=b))
                    model.tick()
    return dict(result)


def gpu(torch,n):
    if n<1 or n>128 or n%4:
        raise ValueError('expected a multiple of 4 through 128')
    torch.cuda.set_per_process_memory_fraction(0.025)
    device=torch.device('cuda')
    idx=torch.arange(n,device=device,dtype=torch.int32)
    k=idx[None,:,None,None]
    b=idx[None,None,:,None]+1
    t=idx[None,None,None,:]
    labels=('active','last_only','ignore_if_active','add_stacks','add_durations','inclusive_expiry')
    total=torch.zeros(len(labels),device=device,dtype=torch.int64)
    torch.cuda.synchronize()
    start=perf_counter()
    for start_a in range(0,n,4):
        a=idx[start_a:start_a+4,None,None,None]+1
        old=k+t<a
        new=t<b
        baseline=old|new
        different=[
            baseline,baseline!=new,baseline!=torch.where(k<a,old,new),
            baseline.byte()!=(old.byte()+new.byte()),
            baseline!=(t<(a-k).clamp_min(0)+b),
            baseline!=((k+t<=a)|(t<=b))]
        total+=torch.stack([x.count_nonzero() for x in different])
    torch.cuda.synchronize()
    elapsed=perf_counter()-start
    observed=dict(zip(labels,total.tolist()))
    expected=counts(n)
    if observed!=expected:
        raise ValueError(f'CPU disagreement {observed} {expected}')
    return dict(cases=n**4,horizon=n,counts=observed,cpu_disagreements=0,
                seconds=elapsed,peak_allocated=torch.cuda.max_memory_allocated(),
                device=torch.cuda.get_device_name())


if __name__=='__main__':
    import torch
    print(json.dumps(gpu(torch,128)))
