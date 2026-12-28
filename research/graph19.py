"""Replay a fixed-shape GPU inference graph without changing reduction order.

Checkpoint, dtype and batch size are immutable for a graph. Input rows are
copied each call. This graph does not cache previously computed scores.
"""
import json
if __package__:
    from . import infer19 as t
else:
    import infer19 as t


class _DeviceOps:
    """Build columns with device copies, avoiding host pointer tables in capture."""
    def __init__(self,cp):
        self.cp=cp

    def __getattr__(self,key):
        return getattr(self.cp,key)

    def stack(self,columns,axis=1):
        if axis!=1:
            raise ValueError('Expected columns')
        out=self.cp.empty((len(columns[0]),len(columns)),dtype=columns[0].dtype)
        for i,col in enumerate(columns):
            out[:,i]=col
        return out

    def concatenate(self,columns,axis=1):
        if axis!=1:
            raise ValueError('Expected matrix columns')
        out=self.cp.empty((len(columns[0]),sum(c.shape[1] for c in columns)),dtype=columns[0].dtype)
        i=0
        for col in columns:
            out[:,i:i+col.shape[1]]=col
            i+=col.shape[1]
        return out


def ordered(cp,x,model,params):
    cp=_DeviceOps(cp)
    # Public validation occurs before capture and on every replay.
    basis=next(t.r._war(cp,x.astype(cp.float64,copy=False)))[2]
    prior=cp.concatenate([cp.sum(basis*model['a'+str(i)],axis=2) for i in range(8)],axis=1)
    mean,std,left,right=params
    f=t.p.transform(cp,t.p.features(cp,x),mean,std)
    return prior/8,f


class FixedGraph:
    """Single-stream inference on resident features with explicit input checks."""
    def __init__(self,cp,x,model,params):
        t.r._inputs(cp,'war17',x)
        self.cp=cp
        self.stream=cp.cuda.Stream(non_blocking=True)
        self.device=x.device.id
        self.source=x.copy()
        self.model={key:v.copy() for key,v in model.items() if key.startswith('a')}
        self.params=tuple(v.copy() for v in params)
        cp.cuda.get_current_stream().synchronize()
        # Keep captured scratch addresses alive and isolated from other streams.
        self.pool=cp.cuda.MemoryPool()
        with self.stream, cp.cuda.using_allocator(self.pool.malloc):
            for _ in range(3):
                ordered(cp,self.source,self.model,self.params)
            self.stream.synchronize()
            self.stream.begin_capture()
            try:
                self.dest=ordered(cp,self.source,self.model,self.params)
            finally:
                self.graph=self.stream.end_capture()

    def __call__(self,x):
        cp=self.cp
        if x.shape!=self.source.shape or x.dtype!=self.source.dtype or x.device.id!=self.device:
            raise ValueError('Need a matching batch, dtype and GPU')
        mask=t.r.legal(cp,'war17',x)
        caller=cp.cuda.get_current_stream()
        self.stream.wait_event(caller.record())
        with self.stream:
            self.source[...] = x
            self.graph.launch(stream=self.stream)
            prior,f=self.dest
            left,right=self.params[2:]
            result=cp.where(mask,prior+(f@left)@right,-cp.inf)
            done=self.stream.record()
        caller.wait_event(done)
        return result


def benchmark(cp,path):
    model=t.r.load(cp,'war17',path)
    panels=[t.p.war.war17.sample(cp,16384,seed,shift=hard)[0]
            for seed,hard in ((19021,False),(19031,True))]
    states=cp.stack(panels,axis=1).reshape(-1,16)
    params,_=t.training(cp,model,states)
    reports={}
    for n in (128,2048,32768):
        x=states[:n]
        expected,ms=t.measure(cp,lambda:t.original(cp,model,x,params),7)
        graph=FixedGraph(cp,x,model,params)
        got,fast=t.measure(cp,lambda:graph(x),7)
        second=cp.ascontiguousarray(x[::-1])
        check=t.compare(cp,t.original(cp,model,second,params),graph(second))
        reports[n]=dict(original=ms,replay=fast,reverse=check,**t.compare(cp,expected,got))
    return reports


if __name__=='__main__':
    import sys
    import cupy as cp
    print(json.dumps(benchmark(cp,sys.argv[1]),allow_nan=False))
