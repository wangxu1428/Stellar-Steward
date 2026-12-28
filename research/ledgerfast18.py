"""Batched NumPy ledger for resident synthetic checks.

reference accepts the original ledger14 rows unchanged. generate uses the
same ranges, conditional distributions and leading traps, but NumPy PCG64
does NOT replay Python random.Random. Retain stream identity with the seed.
"""
import numpy as np
if __package__:
    from . import ledger14 as old
else:
    import ledger14 as old

STREAM='ledgerfast18-pcg64-v1'
_LOW=np.zeros(60,dtype=np.int64)
_LOW[6:12]=_LOW[30:42]=-10**9
_LOW[50:55]=1
_HIGH=np.full(60,10**9,dtype=np.int64)
_HIGH[45:50]=10**6
_HIGH[55:57]=24
_HIGH[59]=31
_MONTHS=np.arange(1,25,dtype=np.int64)


def generate(count,seed=old.SEED):
    """Draw packed random rows in batches. Rows before the first draw are traps."""
    if isinstance(count,(bool,np.bool_)) or not isinstance(count,(int,np.integer)) or count<0:
        raise ValueError('Invalid sample count')
    rng=np.random.Generator(np.random.PCG64(seed))
    x=np.empty((count,60),dtype=np.int64)
    traps=old.traps()
    for i,(_,row) in enumerate(traps[:count]):
        x[i]=row
    n=count-len(traps)
    if n<=0:
        return x
    out=x[len(traps):]
    index=np.arange(len(traps),count)
    rich=index%4==0
    def draw(start,end,lo,hi):
        out[:,start:end]=rng.integers(lo,hi+1,size=(n,end-start),dtype=np.int64)
    draw(0,5,12000,70000)
    draw(5,6,0,150000)
    draw(6,11,-4000,5000)
    draw(11,12,-2500,19000)
    out[rich,11]=130000
    draw(12,18,0,9000)
    draw(18,24,0,15000)
    draw(24,30,0,24000)
    draw(30,42,-2500,3500)
    draw(42,45,0,9000)
    draw(45,50,0,13)
    out[rich,45:50]=200
    draw(50,55,200,7000)
    draw(55,57,0,24)
    draw(57,58,0,26)
    draw(58,59,0,14)
    out[:,58]+=out[:,55]
    draw(59,60,0,31)
    out[rich|(index%3!=0),59]=31
    return x


def _first(out,negative,balances):
    # Row-major temporal order implements tie breaking by month then resource.
    flat=negative.reshape(len(out),-1)
    idx=flat.argmax(1)
    gap=-balances.reshape(len(out),-1)[np.arange(len(out)),idx]
    out[:,0]=idx//6
    out[:,1]=idx%6
    out[:,2]=gap
    out[gap<=0]=(-1,-1,0)
    # A filtered-out first balance may itself be negative in the cut query.
    out[~flat[np.arange(len(out)),idx]]=(-1,-1,0)


def _batch(x,y):
    n=len(x)
    row=np.arange(n)
    m1,start,done0,done1,trade=x[:,55:].T
    path=np.zeros((n,25,6),dtype=np.int64)
    # Two prefix sums. First update rates at each completion, then inject
    # one-time bills and quarterly losses before accumulating monthly cash.
    path[:,1,:]=x[:,6:12]
    for done,col in ((done0,30),(done1,36)):
        active=done<24
        path[row[active],done[active]+1]+=x[active,col:col+6]
    np.cumsum(path,axis=1,out=path)
    path[:,0]=x[:,:6]-x[:,12:18]
    path[row,m1]-=x[:,18:24]
    path[row,start]-=x[:,24:30]
    path[:,3::3,2:5]-=x[:,[43,42,44]][:,None,:]
    np.cumsum(path,axis=1,out=path)

    # Integer ceiling, excluding day-zero financing. Unlike the CUDA fast
    # path, post actual clipped orders to each account before finding gaps.
    need=y[:,:5]
    need[:]=-(path[:,1:,:5]//(_MONTHS[:,None]*old.UNIT)).min(1)
    np.maximum(need,0,out=need)
    allowed=(trade[:,None] & (1<<np.arange(5)))!=0
    orders=y[:,5:10]
    orders[:]=np.where(allowed,np.minimum(need,x[:,45:50]),0)
    bill=(orders*x[:,50:55]).sum(1)
    y[:,16]=bill
    path[:,1:,:5]+=orders[:,None,:]*(_MONTHS[:,None]*old.UNIT)
    path[:,1:,5]-=bill[:,None]*_MONTHS
    y[:,10:16]=path[:,-1]
    neg=path<0
    reserve=path[:,:24,5]<bill[:,None]
    pre=reserve.argmax(1)
    short=reserve[row,pre]
    y[:,21]=np.where(short,pre,-1)
    y[:,22]=np.where(short,bill-path[row,pre,5],0)
    limited=orders<need
    y[:,17]=(neg[:,0,:].any(1)*old.UPFRONT+
             (limited&~allowed).any(1)*old.LOCKED+
             (limited&allowed).any(1)*old.CAP+
             neg[:,1:,5].any(1)*old.CASH+short*old.PREPAY)
    _first(y[:,18:21],neg,path)
    neg[:,0,:]=False
    neg[:,:,5]=False
    _first(y[:,23:26],neg,path)


def reference(x):
    """Return C-contiguous int64 [n,26], keeping temporary paths bounded."""
    if (not isinstance(x,np.ndarray) or x.ndim!=2 or x.shape[1]!=60 or
            x.dtype!=np.int64):
        raise ValueError('Expected int64 [n,60]')
    y=np.empty((len(x),26),dtype=np.int64)
    for offset in range(0,len(x),4096):
        part=x[offset:offset+4096]
        if (part<_LOW).any() or (part>_HIGH).any() or (part[:,58]<part[:,55]).any():
            raise ValueError('Invalid ledger input range or project dates')
        _batch(part,y[offset:offset+4096])
    return y
