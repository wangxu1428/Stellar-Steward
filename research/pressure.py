"""Synthetic stress tests, no save or game data. Python 3.10+, NumPy, CuPy (CUDA)."""
import json
import numpy as np
import cupy as cp
import heapq

SEED=28199014
N=262144
K=2048
rng=np.random.default_rng(SEED)
def r(a,b):return rng.integers(a,b+1,N,dtype=np.int64)
def count(a):return int(cp.count_nonzero(a))
def test():
    result=dict(seed=SEED,n=N,paired_per_test=K,device=cp.cuda.runtime.getDeviceProperties(0)['name'].decode())
    # Four parallel identical yards, each has its own busy-until and travel.
    # One ship type per case, no additional costs or attrition. Deadline in days.
    x=np.stack([r(1,12),r(45,150),r(1,4),r(1,30),r(1,32),r(90,510),r(0,180),r(0,90),r(0,90),r(0,90),r(0,90)])
    n,d,slots,used,cap,due,lag,*q=cp.asarray(x)
    gross=(cp.maximum(d,(n*d+slots-1)//slots)<=due)
    feasible=used+n<=cap
    def ready(t):
        return sum(cp.maximum(0,t-lag-w)//d*(slots>i) for i,w in enumerate(q))
    depart=sum(cp.maximum(0,due-w)//d*(slots>i) for i,w in enumerate(q))>=n
    done=ready(due)>=n
    zero_queues=(n+slots-1)//slots*d<=due
    parts=[gross&~feasible,gross&feasible&~zero_queues,gross&feasible&zero_queues&~depart,gross&feasible&depart&~done]
    assert count(gross&~(feasible&done))==sum(map(count,parts))
    result['ships']=dict(gross=count(gross),ready=count(done&feasible),command=count(parts[0]),indivisible=count(parts[1]),queue=count(parts[2]),transit=count(parts[3]))
    chk=cp.stack([feasible,depart,done]).get()
    for i in rng.choice(N,K,replace=False):
        m,days,s,u,c,t,l,*busy=map(int,x[:,i])
        heap=busy[:s];heapq.heapify(heap)
        for _ in range(m):
            end=heapq.heappop(heap)+days
            heapq.heappush(heap,end)
        assert chk[:,i].tolist()==[u+m<=c,end<=t,end+l<=t]
    # Six months. Existing orders already accounted for in net cash.
    # Integer price stress up to 20%, settlement before monthly inflow vs after it.
    x=np.stack([r(1,480),r(-25,75),r(1,12),r(1,42)])
    bank,flow,price,order=cp.asarray(x)
    budget=cp.maximum(0,cp.minimum(bank,bank//6+flow))
    flat=cp.minimum(order,budget//price)
    # money measured in fifths. Need x*p*t <= bank+(t-1)*flow and bank+t*flow.
    def bound(p,net):
        return cp.minimum(cp.minimum(order,bank*5//p),cp.minimum((bank+5*net)*5//(6*p),(bank+6*net)*5//(6*p)))
    exact=bound(price*6,flow)
    best=cp.maximum(0,exact)
    assert count(best>flat)==0
    risky=(flat>0)&(flat>exact)
    result['orders']=dict(positive=count(flat>0),stress_short=count(risky),reduced_but_positive=count(risky&(best>0)),no_order_affordable=count(exact<0))
    values=exact.get()
    for i in rng.choice(N,K,replace=False):
        b,f,p,o=map(int,x[:,i])
        limit=-1
        for amount in range(o+1):
            bal=b*5
            for _ in range(6):
                bal-=amount*p*6
                if bal<0:break
                bal+=5*f
                if bal<0:break
            else:limit=amount
        assert max(-1,int(values[i]))==limit
    # Additional 5 percentage points of pop size reduction. Other size nonnegative.
    # Size in 1/1000 units. Count only progress gains from the modeled threshold.
    x=np.stack([r(0,112),r(1,2000),r(30,240)])
    pct,groups,other=cp.asarray(x)
    base=other*1000+groups*5*cp.maximum(0,100-pct)
    further=other*1000+groups*5*cp.maximum(0,100-pct-5)
    save=base-further
    prof=cp.maximum(base-100000,0)-cp.maximum(further-100000,0)
    result['size']=dict(clipped=count(pct>=100),below=count((save>0)&(prof==0)),effective=count(prof>0))
    assert sum(result['size'].values())==N
    sample=rng.choice(N,K,replace=False)
    for i,benefit in zip(sample,prof.get()[sample]):
        p,g,o=map(int,x[:,i])
        def cost(discount):
            return max(0,1000*(o-100)+g*max(0,500-discount*5))
        assert cost(p)-cost(p+5)==benefit
    # Eligibility of following turns can change. Compare fixed vs known alternating pools.
    w,rest,nextw,nextrest=cp.asarray(np.stack([r(1,20),r(1,200),r(0,20),r(1,200)]))
    p=w/(w+rest);v=nextw/(nextw+nextrest)
    diff=((1-p)**3-(1-p)*(1-v)**2)*100
    result['draw']=dict(optimistic_10pp=count(diff < -10),pessimistic_10pp=count(diff >10),zero_later=count(nextw==0))
    ref=cp.stack([p,v,diff]).get()
    for i in rng.choice(N,K,replace=False):
        p1,p2,delta=map(float,ref[:,i])
        def included(q):
            return p1+(1-p1)*q+(1-p1)*(1-q)*q
        assert abs((included(p2)-included(p1))*100-delta)<1e-10
    result['errors']=0
    return result
if __name__=='__main__':
    assert __debug__
    print(json.dumps(test()))
    cp.cuda.runtime.deviceSynchronize()
    cp.get_default_memory_pool().free_all_blocks()
    cp.get_default_pinned_memory_pool().free_all_blocks()
