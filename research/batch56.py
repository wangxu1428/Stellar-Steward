"""Streaming economic stress tests, with optional one-month CUDA graph replay.

Every row is autonomous. Only the first block has historical openings; the rest
are deterministic counterfactuals and must never increase the observed sample.
"""
from types import SimpleNamespace
from time import perf_counter
import torch
from .production56 import inputs
from .industrial56 import start,init,month,digest,split,WIDTH


def panel(root):
    return start(root,'main')['empires']+start(root,'second')['empires']


def expand(seats,copies,device):
    if type(copies) is not int or copies<1 or copies>4096:
        raise ValueError('invalid batch expansion')
    original=inputs(seats,device)
    n=len(seats)
    idx=torch.arange(n,device=device).repeat(copies)
    tiled={k:v.index_select(0,idx) for k,v in vars(original).items()}
    b=SimpleNamespace(**tiled)
    # A fixed, reproducible stress panel. Vary inventories, not the accounting
    # identity, opening payroll or written obligations. No historical outcomes.
    variant=torch.arange(copies,device=device).repeat_interleave(n)[:,None]
    axes=torch.arange(8,device=device)[None,:]
    scale=750+((variant*103+idx[:,None]*29+axes*67+variant*axes*3)%501)
    scale=torch.where((variant==0)|(axes==5),1000,scale)
    b.stock=(b.stock*scale//1000).minimum(b.limit)
    labels=[('full','cautious','urgent')[i%3] for i in range(copies) for _ in seats]
    return b,labels


class Stream:
    def __init__(self,b,labels):
        self.b=b
        self.s,self.f=init(b,labels)
        self.s.elapsed=b.stock.new_zeros(())
        self.current=b.stock.new_zeros(len(labels),WIDTH)
        self.sums=torch.zeros_like(self.current)
        self.fail=b.stock.new_zeros(len(labels))
        self.short=b.stock.new_zeros(len(labels))

    def step(self):
        s=self.s
        stored=vars(s).copy()
        r,e=month(self.b,s,self.f)
        self.current.copy_(r)
        self.sums.add_(r)
        self.fail.add_(e.any(-1))
        self.short.add_(split(r)['unmet'].any(-1))
        # Every replay consumes the previous settlement. Newly allocated
        # tensors must be materialized in the original capture buffers.
        for k,initial in stored.items():
            updated=getattr(s,k)
            if updated is not initial:
                initial.copy_(updated)
                setattr(s,k,initial)

    def check(self,months):
        if self.fail.any():
            raise ArithmeticError('nonzero conservation check')
        if int(self.s.elapsed)!=months:
            raise ArithmeticError('time did not advance')
        ending=split(self.current)['stock']
        if not torch.equal(ending,self.s.stock.masked_fill(~self.b.valid,-1)):
            raise ArithmeticError('stale graph state')


@torch.inference_mode()
def run(seats,copies,months=240,device='cuda',graph=False):
    if type(months) is not int or not 1<=months<=240:
        raise ValueError('invalid horizon')
    cuda=str(device).startswith('cuda')
    if graph and not cuda:
        raise ValueError('CUDA graph requires a CUDA device')
    if cuda:
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
    launch=perf_counter()
    b,labels=expand(seats,copies,device)
    count=len(labels)
    trace=b.stock.new_empty((1,months,len(seats),WIDTH))
    if graph:
        stream=torch.cuda.Stream()
        stream.wait_stream(torch.cuda.current_stream())
        with torch.cuda.stream(stream):
            warm=Stream(b,labels)
            for _ in range(3):
                warm.step()
            del warm
        torch.cuda.current_stream().wait_stream(stream)
    state=Stream(b,labels)
    if graph:
        g=torch.cuda.CUDAGraph()
        with torch.cuda.graph(g,stream=stream):
            state.step()
    if cuda:
        torch.cuda.synchronize()
    ready=perf_counter()
    for t in range(months):
        if graph:
            g.replay()
        else:
            state.step()
        trace[0,t].copy_(state.current[:len(seats)])
    if cuda:
        torch.cuda.synchronize()
    finish=perf_counter()
    state.check(months)
    peak=torch.cuda.max_memory_allocated() if cuda else 0
    # Count actual rows, not arithmetic fields, as throughput.
    last=split(state.current)
    actions=last['counts'].sum(0)
    return dict(device=torch.cuda.get_device_name() if cuda else 'cpu',graph=graph,
                peak=peak,empires=count,months=months,steps=count*months,
                actual_openings=len(seats),shortages=int(state.short.sum()),
                setup_s=round(ready-launch,6),rollout_s=round(finish-ready,6),
                per_s=round(count*months/(finish-ready),1),
                incl_setup=round(count*months/(finish-launch),1),
                opening_trace=digest(trace),terminal=digest(state.current),
                monthly_sum=digest(state.sums),totals=actions.tolist(),
                violations=int(state.fail.sum()))
