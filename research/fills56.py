"""Search additional small-lot executions from endpoint quotes; never read cash outcomes."""
from itertools import combinations,product
import torch
from .calendar56 import curve,stagger,value


def templates(sizes,count):
    # Restricted execution hypotheses, not all partitions of the volume.
    options=(1,5,10)
    return [units for units in product(options,repeat=count) if sum(units) in sizes]


def longer(trial,last,lots,early,late,unresolved,count):
    sizes=lots.abs()[unresolved].unique().tolist()
    choices=templates(sizes,count)
    exact=torch.zeros_like(last,dtype=torch.bool)
    if not choices:
        return exact
    arity=lots.new_tensor(choices)
    ref,seq=(unresolved[:,None]&(lots.abs()[:,None]==arity.sum(1))).nonzero().T
    signed=arity[seq]*lots[ref,None].sign()
    cases=torch.zeros_like(last)
    minimum=torch.full_like(last,10**15)
    maximum=-minimum
    prior_min=minimum.clone()
    prior_max=maximum.clone()
    moments=lots.new_tensor(list(combinations(range(30),count))).T
    capacity=max(1,120000//len(ref))
    for phase in moments.split(capacity,dim=1):
        current=trial.levels[ref[:,None],phase[0]]
        cumulative=torch.zeros_like(current)
        after_switch=cumulative
        low=cumulative
        high=cumulative
        for i in range(count):
            if i:
                current=stagger(current,phase[i]-phase[i-1])
            chunk=signed[:,i,None]
            g,current=curve(current,chunk)
            start=value(g,chunk,early[ref,None])
            finish=value(g,chunk,late[ref,None])
            # Allow any one timing of a policy transition. Compute the
            # per-leg envelope, without comparing it with the observed payment.
            low=torch.minimum(low,cumulative-after_switch+start-finish)
            high=torch.maximum(high,cumulative-after_switch+start-finish)
            cumulative=cumulative+start
            after_switch=after_switch+finish
        hit=stagger(current,30-phase[-1])==last[ref,None]
        cases.index_add_(0,ref,hit.sum(1))
        for cash,bucket,op in [(low+after_switch,minimum,'amin'),(high+after_switch,maximum,'amax'),
                               (cumulative,prior_min,'amin'),(cumulative,prior_max,'amax')]:
            fill=10**15 if op=='amin' else -10**15
            edge=getattr(cash.masked_fill(~hit,fill),op)(1)
            bucket.scatter_reduce_(0,ref,edge,op)
    exact=cases>0
    trial.mid=torch.where(exact,(prior_min+prior_max)//2,trial.mid)
    trial.lo=torch.where(exact,minimum,trial.lo)
    trial.hi=torch.where(exact,maximum,trial.hi)
    trial.n=torch.where(exact,cases,trial.n)
    return exact
