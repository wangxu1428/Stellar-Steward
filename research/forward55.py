"""Blind accounting stress experiment. Only forecast() may produce forward decisions."""
from pathlib import Path
import json
import torch
from .joint54 import KEYS, ARMS, S, bound, metrics, load
from .cost55 import tradition_cost

POLICIES=('constant','balanced','mining','energy','tradition_only','mixed_jobs')
MONTHS=240


def forecast(opening,payroll,months=MONTHS):
    # No arm labels, time series, observed actions, or settlement residuals.
    if opening.shape!=(11,27) or payroll.shape!=(11,2) or not 1<=months<=MONTHS:
        raise ValueError('one opening frame required')
    if (opening[:,16:19]<=0).any() or (payroll<=0).any() or opening[:,24].any():
        raise ValueError('unsupported starting population or unfinished initial site')
    n=len(POLICIES)
    stock=opening[:,:8].expand(n,-1,-1).clone()
    net=opening[:,8:16].expand_as(stock).clone()
    pop=opening[:,16].expand(n,-1).clone()
    work=opening[:,17:19].expand(n,-1,-1).clone()
    seats=torch.zeros_like(work)
    policy=torch.arange(n,device=stock.device)[:,None]
    active=(policy>0)&(policy!=4)
    mixed=policy==5
    timer=torch.zeros_like(pop)
    task=torch.zeros_like(pop)
    picks=torch.zeros_like(pop)
    growth_remainder=torch.zeros_like(pop)
    starts=torch.zeros_like(pop)
    completed=torch.zeros_like(pop)
    snapshots=[]
    for _ in range(months):
        # Scenario assumptions: one lane, 200 positions per site. Reserve an extra
        # month of deficits. A start pays once, before this month's production.
        backlog=pop-opening[:,16]-200*completed
        start=(active&(timer==0)&(stock[...,1]>=300*S+(-net[...,1]).clamp_min(0))&
               (~mixed|(backlog>=0)))
        choose_mine=(policy==2)|((policy==1)&(net[...,1]<=net[...,0]))
        task=torch.where(start,choose_mine.long(),task)
        timer=torch.where(start,8,timer)
        stock[...,1]-=start.long()*300*S
        starts+=start.long()
        # Simplified tradition spending with size held at the base threshold.
        cost=tradition_cost(picks,torch.ones_like(pop),torch.full_like(pop,100))
        adopt=(policy!=0)&(stock[...,7]>=cost)
        stock[...,7]-=adopt.long()*cost
        picks+=adopt.long()
        stock=bound(stock+net,KEYS)
        finish=timer==1
        timer=(timer-1).clamp_min(0)
        completed+=finish.long()
        seats[...,0]+=200*(finish&(task==0)).long()
        seats[...,1]+=200*(finish&(task==1)).long()
        # Unconstrained growth scenario, with integer carry. Only new population
        # can fill the extra jobs. Existing jobs are not counted a second time.
        growth_remainder+=pop*5*active.long()
        pop+=growth_remainder//2000
        growth_remainder%=2000
        spare=pop-opening[:,16]-(work-opening[:,17:19]).sum(-1)
        demand=seats-(work-opening[:,17:19])
        hire0=torch.minimum(spare,demand[...,0])
        hire1=torch.minimum(spare-hire0,demand[...,1])
        # A separate counterfactual keeps the opening share of each occupation.
        # Other new employees earn no additional modeled basic-resource wages.
        filled=torch.minimum(pop-opening[:,16],200*completed)
        share=opening[:,17:19]*filled[...,None]//opening[:,16,None]
        work=torch.where(mixed[...,None],opening[:,17:19]+share,
                         work+torch.stack((hire0,hire1),-1))
        added=(work-opening[:,17:19])*payroll//opening[:,17:19]
        net[...,:2]=opening[:,8:10]+added
        net[...,0]-=S*completed
        snapshots.append(torch.cat((stock,net,pop[...,None],work,timer[...,None],
                                    starts[...,None],completed[...,None],picks[...,None]),-1))
    result=torch.stack(snapshots,1)
    if (result[...,20]-result[...,21]!=(result[...,19]>0).long()).any():
        raise ArithmeticError('queue accounting')
    if ((result[...,17:19]-opening[:,17:19]).sum(-1)>result[...,16]-opening[:,16]).any():
        raise ArithmeticError('overallocated population')
    return result


def score(pred,a):
    # Broadcast a single set of predictions across the three observed histories.
    target=a[None,:,1:,:,:8]
    err=pred[:,None,...,:8]-target
    valid=(target[0]>=0)&(a[:,:1,:,:8]>=0)
    result={}
    for k,label in enumerate(POLICIES):
        e=err[k]
        record=dict(all=metrics(e,valid),arms={arm:metrics(e[i],valid[i]) for i,arm in enumerate(ARMS)},
                    checkpoints={t:metrics(e[:,t-1],valid[:,t-1]) for t in (1,12,60,120,240)},
                    by_resource={r:metrics(e[...,i],valid[...,i]) for i,r in enumerate(KEYS)},
                    actions=pred[k,-1,:,20:].sum(0).tolist())
        for label2,lo,hi in [('pop',16,17),('jobs',17,19)]:
            observed=a[:,1:,:,lo:hi]
            diff=(pred[k,None,:,:,lo:hi]-observed).abs()
            keep=observed>=0
            record[label2]=dict(n=int(keep.sum()),abs_sum=int(diff[keep].sum()))
        result[label]=record
    return result


def evaluate(path):
    series=load(path)[0]
    if not (series[:,:1,:,:27]==series[0:1,:1,:,:27]).all():
        raise ValueError('unequal opening')
    raw=json.loads((path/'initial.json').read_bytes())
    if raw['seed']!=json.loads((path/'manifest.json').read_bytes())[0]['seed']:
        raise ValueError('payroll seed')
    first=torch.from_numpy(series[0,0,:,:27].copy())
    payroll=torch.tensor(raw['opening'])[:,:2].clone()
    gpu=forecast(first.cuda(),payroll.cuda())
    cpu=forecast(first,payroll)
    if not torch.equal(cpu,gpu.cpu()):
        raise ArithmeticError('CPU/GPU divergence')
    target=torch.from_numpy(series).cuda()
    return score(gpu,target)
