"""One six-month reinforcement deadline. CPU enumerates actions; GPU bounds monthly orders."""
import heapq
import json
import numpy as np
import cupy as cp
N=131072
K=1024
SEED=28199015
# Inputs are hypothetical and unit-scaled. One ship consumes one command point.
rng=np.random.default_rng(SEED)
def r(a,b):return rng.integers(a,b+1,N,dtype=np.int64)
# Backward scheduling with identical ships and a common deadline. Each yard has its own
# release time. Start as late as possible, spending alloys at the start of construction.
def replay(x):
    target,room,days,travel,b1,b2,price,bank,cash,stock,net,ore,flow,jobs=map(int,x)
    if room<target:return -1
    heap=[]
    for yard,busy in enumerate([b1,b2]):
        latest=180-travel-days
        if latest>=busy:heapq.heappush(heap,(-latest,yard,busy))
    bills=[0]*7
    for _ in range(target):
        if not heap:return -1
        t,yard,busy=heapq.heappop(heap)
        bills[(-t)//30]+=86
        if -t-days>=busy:heapq.heappush(heap,(t+days,yard,busy))
    for labor in range(jobs+1):
        for order in range(11):
            a,m,b=stock,ore,bank*5
            for t in range(7):
                a-=bills[t]
                if min(a,m,b)<0:break
                if t==6:return 11*labor+order
                b-=6*price*order
                if b<0:break
                b+=cash*5
                # Additional staff become productive after the first monthly settlement.
                a+=net+order+3*labor*(t>=1)
                m+=flow-6*labor*(t>=1)
    return -1
def run():
    x=np.stack([r(1,5),r(1,7),r(30,75),r(0,60),r(0,60),r(0,90),
                r(3,8),r(10,420),r(-5,35),r(0,300),r(-5,25),r(0,300),r(-5,45),r(0,6)])
    target,room,d,lag,b1,b2,price,bank,cash,stock,net,ore,flow,jobs=cp.asarray(x)
    t=cp.arange(7)[:,None]
    def solve(q1,q2,trip,rate):
        finish=180-trip
        # Capacity strictly after the last day of month bucket t.
        def available(bound):
            return sum(cp.maximum(0,finish-cp.maximum(bound,q))//d for q in (q1,q2))
        can=(room>=target)&(available(0)>=target)
        due=cp.maximum(0,target-available((t+1)*30))*86
        crew=cp.arange(7)[:,None,None]
        active=cp.maximum(0,t-1)
        gap=due-stock-net*t-active*3*crew
        amt=cp.maximum(0,cp.max((gap[:,1:]+t[1:]-1)//t[1:],axis=1))
        ok=can&(gap[:,0]<=0)&(crew[:,0]<=jobs)&(amt<=10)
        ok&=cp.all(ore+flow*t-active*6*crew>=0,axis=1)
        ok&=cp.all((bank+cp.minimum((t[1:]-1)*cash,t[1:]*cash))*5>=rate*price*amt[:,None,:]*t[1:],axis=1)
        val=cp.min(cp.where(ok,crew[:,0]*11+amt,99),axis=0)
        return cp.where(val==99,-1,val)
    shortcut=solve(0,0,0,5)
    route=solve(b1,b2,lag,5)
    safe=solve(b1,b2,lag,6)
    assert not bool(cp.any((safe>=0)&((route<0)|(safe<route))))
    actual=safe.get()
    for i in rng.choice(N,K,replace=False):
        assert replay(x[:,i])==actual[i],i
    def n(u):return int(cp.count_nonzero(u))
    return dict(seed=SEED,n=N,paired=K,errors=0,device=cp.cuda.runtime.getDeviceProperties(0)['name'].decode(),
                shortcut=n(shortcut>=0),lost_after_timing=n((shortcut>=0)&(route<0)),with_timing=n(route>=0),
                lost_after_price=n((route>=0)&(safe<0)),safe=n(safe>=0),changed=n((safe>=0)&(safe!=shortcut)),
                both=n((safe>=11)&(safe%11>0)),new_staff=n(safe>=11),purchases=n((safe>=0)&(safe%11>0)))
if __name__=='__main__':
    assert __debug__
    print(json.dumps(run()))
    cp.cuda.runtime.deviceSynchronize()
    cp.get_default_memory_pool().free_all_blocks()
    cp.get_default_pinned_memory_pool().free_all_blocks()
