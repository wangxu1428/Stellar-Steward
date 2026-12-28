"""Incremental 24-month counterfactuals. Inputs are independent country scenarios.

A shared shock must be applied to EVERY affected input row. Markets take fixed
quotes, not a clearing price. No side effects or claims about game legality.
All money and resources are integer thousandths, order sizes are whole units.
"""
import itertools
import numpy as np
if __package__:
    from . import industry14
else:
    import industry14

GOODS = ('minerals','energy','food','alloys','consumer_goods','trade')
# Input columns after quotes: available groups, mine and forge openings;
# sites; parallel lanes, remaining naval capacity, queue and travel days;
# extra monthly war draw in runway18 order; desired hulls.
FIELDS = dict(stock=6, net=6, buy=5, sell=5, cap=5, jobs=3, sites=2,
              yard=4, demand=3, target=1)
LIMIT = dict(stock=10**10, net=10**8, buy=10**6, sell=10**6, cap=1000,
             jobs=10000, sites=1, yard=100000, demand=10**8, target=2)
PLANS = tuple(itertools.product(range(3),repeat=3))  # job, site, hull count
# Structure is compiled into the projection. All 27 alternatives are priced,
# so a changed quote can replace a project even if stock did not change.
DEPS = {
    'staff': ('jobs',),
    'construction': ('staff','sites'),
    'reinforce': ('yard','target'),
    'flow': ('stock','net','demand','reinforce'),
    'orders': ('flow','buy','sell','cap'),
    'runway': ('flow','orders'),
    'choice': ('construction','reinforce','runway','sell'),
}


class Planner:
    """Fixed-schema DAG. A cache belongs to one ordered list of empire IDs."""

    def __init__(self,xp=np):
        self.xp = xp
        self.spec = spec = industry14.example(24)
        self.plans = xp.asarray(PLANS,dtype=xp.int64)
        self.clock = xp.arange(25,dtype=xp.int64)[None,None,:]
        # Select only the tracked accounts from industry14's MEFACTG.
        def goods(v):
            return np.asarray(v,dtype=np.int64)[[0,1,2,3,6,5]]
        self.ship_cost = xp.asarray(goods(spec['ship_cost']))
        self.upkeep = xp.asarray(goods(spec['ship_upkeep']))
        schedule = np.zeros((27,25,6),dtype=np.int64)
        t = np.arange(25)[:,None]
        for i,(job,site,_) in enumerate(PLANS):
            if job:
                schedule[i] += t*goods(spec['job_net'][job-1])
            if site:
                k=site-1
                schedule[i] -= goods(spec['build_cost'][k])
                delta=goods(spec['job_net'][k])-goods(spec['build_upkeep'][k])
                schedule[i] += np.maximum(t-spec['build_months'][k],0)*delta
        self.projects = xp.asarray(schedule)

    def inputs(self, raw):
        xp=self.xp
        if set(raw)!=set(FIELDS):
            raise ValueError("Unexpected or missing inputs")
        data={}
        n=len(raw['stock'])
        if not n:
            raise ValueError("Empty batch")
        checks=[]
        for key,width in FIELDS.items():
            a=xp.asarray(raw[key])
            if a.shape!=(n,width) or a.dtype.kind!='i':
                raise ValueError(key)
            lo=-LIMIT[key] if key=='net' else 0
            checks.append(((a>=lo)&(a<=LIMIT[key])).all())
            data[key]=a.astype(xp.int64,copy=True)
        if not bool(xp.stack(checks).all()):
            raise ValueError("Out of range")
        return data

    def staff(self,jobs):
        xp=self.xp
        j=self.plans[:,0]
        enough=(j==0)|(jobs[:,j]>0)
        remaining=jobs[:,0,None]-(j!=0).astype(xp.int64)
        return xp.stack((enough & (remaining>=0),remaining),axis=2)

    def construction(self,staff,sites):
        b=self.plans[:,1]
        return ((staff[:,:,0]==1) & ((b==0) |
                ((staff[:,:,1]>0)&(sites[:,self.xp.maximum(0,b-1)]>0))))

    def reinforce(self,yard,target):
        xp=self.xp
        h=self.plans[:,2]
        slots,room,delay,travel=[yard[:,i,None] for i in range(4)]
        days=self.spec['build_days']
        start=(delay+29)//30+xp.zeros_like(h)
        second=start+xp.where(slots>=2,0,(days+29)//30)
        last=xp.where(h==2,second,start)*30+days+travel
        allowed=(h==0)|((h<=target)&(slots>0)&(room>=h*self.spec['ship_cap'])&(last<=720))
        return xp.stack((allowed,xp.where(h>=1,start,25),xp.where(h==2,second,25),
                         xp.where(h==0,-1,last)),axis=2)

    def flow(self,stock,net,demand,reinforce):
        xp=self.xp
        rates=net.copy()
        rates[:,[3,1,4]]-=demand
        t=self.clock
        path=stock[:,None,None,:]+rates[:,None,None,:]*t[:,:,:,None]+self.projects
        for col in (1,2):
            start=reinforce[:,:,col,None]
            path-=(t>=start)[:,:,:,None]*self.ship_cost
            # No upkeep until the first settlement after launch.
            active=xp.maximum(t-start-self.spec['build_days']//30,0)
            path-=active[:,:,:,None]*self.upkeep
        return path

    def orders(self,flow,buy,sell,cap):
        xp=self.xp
        t=self.clock[:,:,1:]
        # Minimum constant monthly buys, or a safe upper bound for monthly sales.
        # No day-zero fill. Sales are permitted only to fund trade deficits.
        spare=(flow[:,:,1:,:5]//(t[:,:,:,None]*1000)).min(2)
        limit=cap[:,None,:]
        purchases=xp.where(buy[:,None,:]>0,xp.minimum(limit,xp.maximum(-spare,0)),0)
        bill=(purchases*buy[:,None,:]).sum(2)
        cash=flow[:,:,1:,5]-bill[:,:,None]*t
        # Receipts at t can cover the next order but never its own prepayment.
        future=cash.copy()
        future[:,:,:-1]-=bill[:,:,None]
        gap=xp.maximum(0,-(future//t).min(2))
        sales=xp.zeros_like(purchases)
        # Deterministic sale priority. Never round a missing quote into a trade.
        for i in (2,0,4,1,3):
            price=sell[:,i,None]
            amount=xp.minimum(xp.maximum(0,spare[:,:,i]),limit[:,:,i])
            use=xp.where(price>0,xp.minimum(amount,(gap+price-1)//xp.maximum(price,1)),0)
            sales[:,:,i]=use
            gap=xp.maximum(0,gap-use*price)
        credit=(sales*sell[:,None,:]).sum(2)
        return xp.concatenate((purchases,sales,bill[:,:,None],credit[:,:,None]),axis=2)

    def runway(self,flow,orders):
        xp=self.xp
        bill=orders[:,:,10]
        delta=xp.concatenate(((orders[:,:,:5]-orders[:,:,5:10])*1000,
                              (orders[:,:,11]-bill)[:,:,None]),axis=2)
        balances=flow+self.clock[:,:,:,None]*delta[:,:,None,:]
        fail=(balances<0).any(3)
        fail[:,:,:-1]|=balances[:,:,:-1,5]<bill[:,:,None]
        first=xp.where(fail.any(2),fail.argmax(2),25)
        return xp.concatenate((first[:,:,None],balances[:,:,-1,:],balances.min(2)),axis=2)

    def choice(self,construction,reinforce,runway,sell):
        xp=self.xp
        hulls=self.plans[:,2]
        eligible=construction & (reinforce[:,:,0]==1)
        # Prefer the longest funded horizon, then requested ships, then assets.
        # Treat unavailable sale quotes as zero liquidation value.
        worth=(runway[:,:,1:6]*sell[:,None,:]).sum(2)+runway[:,:,6]*1000
        for metric in (runway[:,:,0],hulls,worth):
            best=xp.where(eligible,metric,-2**62).max(1,keepdims=True)
            eligible &= metric==best
        return eligible.argmax(1)

    def full(self,raw):
        return self._recompute(self.inputs(raw))

    def _recompute(self,state):
        for key,deps in DEPS.items():
            state[key]=getattr(self,key)(*(state[d] for d in deps))
        return state


class Cache:
    """Incremental over a fixed cohort. Copy on write, commit only on success."""
    def __init__(self,planner,ids,raw):
        self.planner=planner
        self.ids=tuple(ids)
        if len(set(self.ids))!=len(self.ids) or len(self.ids)!=len(raw['stock']):
            raise ValueError("Invalid cohort")
        self._state=planner.full(raw)
        self.counts={k:len(self.ids) for k in DEPS}
        self.mode='initial'

    def snapshot(self):
        return {k:v.copy() for k,v in self._state.items()}

    def update(self,ids,raw):
        p=self.planner
        xp=p.xp
        n=len(self.ids)
        if tuple(ids)!=self.ids or len(raw['stock'])!=n:
            raise ValueError("Cohort changed. Rebuild the graph.")
        state=p.inputs(raw)
        before=self._state
        dirty={k:(before[k]!=v).any(1) for k,v in state.items()}
        # A new settlement affecting every trajectory is cheaper without
        # gathers or comparing 27 x 25 account paths for every country.
        if bool((dirty['stock']|dirty['net']|dirty['demand']).all()):
            self._state=p._recompute(state)
            self.counts={k:n for k in DEPS}
            self.mode='full'
            return self.counts.copy()
        counts={}
        for key,deps in DEPS.items():
            changes=dirty[deps[0]].copy()
            for d in deps[1:]:
                changes |= dirty[d]
            ix=xp.flatnonzero(changes)
            m=counts[key]=len(ix)
            if not m:
                state[key]=before[key]
                dirty[key]=changes
                continue
            args=(state[d] if m==n else state[d][ix] for d in deps)
            result=getattr(p,key)(*args)
            if m==n:
                state[key]=result
            else:
                state[key]=before[key].copy()
                state[key][ix]=result
            dirty[key]=(before[key]!=state[key]).reshape(n,-1).any(1)
        self._state=state
        self.counts=counts
        self.mode='delta'
        return counts.copy()

    def decision(self,idx):
        s=self._state
        i=int(s['choice'][idx])
        job,build,hulls=PLANS[i]
        first=int(s['runway'][idx,i,0])
        return dict(funded=first==25,first_gap=None if first==25 else first,
                    proposal=None if first!=25 else dict(
                        job=('hold','mine','forge')[job],build=('hold','mine','forge')[build],
                        hulls=hulls,arrival=int(s['reinforce'][idx,i,3]) if hulls else None,
                        buys=s['orders'][idx,i,:5].tolist(),sales=s['orders'][idx,i,5:10].tolist(),
                        end=s['runway'][idx,i,1:7].tolist()))
