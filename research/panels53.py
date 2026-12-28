"""Matched-horizon diagnostics on archived lab observations, not an engine benchmark."""
from statistics import median
from .drift53 import settle, summary


def windows(data, months=12):
    """Bucket contiguous records into disjoint sequences, including zero-flow resources."""
    rows=[]
    for trace,frames in enumerate(data['traces']):
        for i in range(0,len(frames)-months,months):
            series=frames[i:i+months+1]
            block=[]
            for k in range(len(data['resources'])):
                items=[s[k] for s in series]
                edits=[x[5] for x in items[1:]]
                block.append(dict(stock=items[0][0], forecast=items[0][4],
                                  edits=edits,
                                  realized=[x[1] for x in items[1:]], target=[x[0] for x in items[1:]]))
            rows.append((trace,i,block))
    return rows


def horizons(data):
    panels=windows(data)
    if not panels:
        raise ValueError('no complete panel')
    rows={h:[] for h in (1,3,6,12)}
    first=None
    for trace,start,block in panels:
        for x in block:
            opening=x['stock']
            true=x['stock']
            for j,moves in enumerate(x['edits']):
                # Model never sees outcomes even between steps.
                opening=settle(opening,moves,x['forecast'])
                true=settle(true,moves,x['realized'][j])
                actual=x['target'][j]
                if true!=actual:
                    first=first or (trace,start,j)
                if j+1 in rows:
                    rows[j+1].append((actual-opening,(opening==0)!=(actual==0)))
    if first:
        raise ArithmeticError('unreconciled historical inventory')
    return {n:summary(g) for n,g in rows.items()}


def measure(data, batches=(128,512,2048,4096)):
    """Repeat panels to size a single subtask. Include gather and 12 sequential transitions."""
    import torch
    panels=windows(data)
    if len(panels)<1:
        raise ValueError('no panels')
    def field(key):
        v=torch.tensor([[x[key] for x in b] for _,_,b in panels],device='cuda',dtype=torch.int64)
        return v if v.ndim==2 else v.permute(2,0,1).contiguous()
    stock,flow,expected=map(field,('stock','realized','target'))
    depth=max(len(seq) for _,_,block in panels for cell in block for seq in cell['edits'])
    edits=[]
    for slot in range(depth):
        values=[[[seq[slot] if slot<len(seq) else 0 for seq in cell['edits']]
                 for cell in block] for _,_,block in panels]
        edits.append(torch.tensor(values,device='cuda',dtype=torch.int64).permute(2,0,1).contiguous())
    timings=[]
    for b in batches:
        if not 1<=b<=4096:
            raise ValueError('batch exceeds measurement envelope')
        torch.cuda.reset_peak_memory_stats()
        indexes=torch.arange(b*9,device='cuda')%len(panels)
        def step(verify=False):
            value=stock.index_select(0,indexes)
            checks=[]
            for j in range(12):
                for layer in edits:
                    value.add_(layer[j].index_select(0,indexes)).clamp_min_(0)
                value.add_(flow[j].index_select(0,indexes)).clamp_min_(0)
                if verify:
                    checks.append((value==expected[j].index_select(0,indexes)).all())
            if verify and not torch.stack(checks).all().item():
                raise ArithmeticError('mismatched GPU balance')
            return value
        step(True)
        for _ in range(2):
            step()
        samples=[]
        for _ in range(9):
            a,z=(torch.cuda.Event(enable_timing=True) for _ in range(2))
            a.record()
            for _ in range(10):
                step()
            z.record()
            z.synchronize()
            samples.append(a.elapsed_time(z)/10)
        timings.append(dict(groups=b,resource_months=b*9*12*len(data['resources']),
                            median_ms=round(median(samples),5),max_ms=round(max(samples),5),
                            peak_allocated_mib=round(torch.cuda.max_memory_allocated()/2**20,3)))
    return dict(device=torch.cuda.get_device_name(),distinct_sequences=len(panels),edit_depth=depth,
                unique_traces=len(set(p[0] for p in panels)),rows=timings)


def report(data):
    """Retrospective audit and causal stress test use the same starting dates."""
    return dict(horizons=horizons(data),ledger_only=measure(data),full_campaign=False)
