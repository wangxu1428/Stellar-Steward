"""Finite monthly industrial schedules before 2250. No game or save access.

Run python -B -m research.industry14 --count 65536 [--gpu] [--scenario file.json].
Call example() for a numerical input template. Supplied scenarios must specify
all inventories, real *free* lanes, jobs, production, costs and travel. No
inference from fleet power. A score is not an instruction to place an order.

MEFACTG = minerals, energy, food, alloys, rare crystals, trade, consumer goods.
Amounts are integer milli-units. Research is milli-points in physics,
engineering, society order. Role rows are mine, forge, lab. One grouping is
100 idle pops. Opening jobs and future projects reserve distinct groups.
Each new site creates one such group of work in this small model. Do not use
this relaxation for unpriced special resources or unavailable buildings.
"""
from __future__ import annotations

import argparse
import json
import random
import time

import numpy as np

SEED = 28199014
RESOURCES = 'MEFACTG'
SCIENCE = ('physics','engineering','society')
ROLES = ('mine','forge','lab')
PLAN = ('mine_now','forge_now','lab_now','mine_start','forge_start','lab_start',
        'ship_start','batch','ships')
OUT = ('failure_month','failure_index','shortfall','hull_months','last_arrival_day',
       'workers','ships',*SCIENCE)+tuple(tag+r for tag in ('end_','low_') for r in RESOURCES)
_DEFAULTS = dict(min_ships=0,science_target=(0,0,0),ship_unlock_month=0,build_slots=3)
_NONE = (0,0,0,-1,-1,-1,-1,0,0)


def example(months=120):
    """Illustrative test inputs, not observations or native prices."""
    return dict(months=months,stock=[1800000,1200000,400000,400000,100000,300000,200000],
        income=[19000,24000,7000,20000,1000,9000,5500],idle_pops=525,
        open=[2,1,1],sites=[1,1,1],build_slots=3,
        job_net=[[8000,-1000,0,0,0,0,0],[-6000,-1000,0,5000,0,0,0],[0,-500,0,0,0,0,-1500]],
        build_cost=[[300000,0,0,0,0,0,0],[400000,0,0,0,0,0,0],[400000,0,0,0,0,0,0]],
        build_upkeep=[[0,1000,0,0,0,0,0],[0,2000,0,0,0,0,0],[0,2000,0,0,0,0,0]],
        build_months=[8,12,12],lab_science=[4000,4000,4000],
        science_income=[45000,41000,44000],science_target=[47000*months]*3,
        slots=3,cap_room=36,ship_cap=2,ship_cost=[0,0,0,250000,0,0,0],
        ship_upkeep=[0,1000,0,400,0,0,0],build_days=215,queue_days=14,travel_days=65,
        min_ships=3,ship_unlock_month=0)


def _integer(n,lo,hi,key):
    if type(n) is not int or not lo<=n<=hi:
        raise ValueError(f'expected integer {key} in {lo}..{hi}')


def _vector(v,length,lo,hi,key):
    if not isinstance(v,(tuple,list)) or len(v)!=length:
        raise ValueError(f'{key} requires {length} entries')
    for n in v:
        _integer(n,lo,hi,key)
    return list(v)


def _scenario(data):
    if not isinstance(data,dict):
        raise ValueError('expected numeric scenario dictionary')
    s={**_DEFAULTS,**data}
    expected=set(example())
    if set(s)!=expected:
        raise ValueError('missing or unexpected scenario keys: '+str(sorted(set(s)^expected)))
    for k,lo,hi in (('months',12,600),('idle_pops',0,10**6),('build_slots',0,3),
                    ('slots',0,10**5),('cap_room',0,10**5),('ship_cap',1,10**5),
                    ('build_days',1,10**6),('queue_days',0,10**6),('travel_days',0,10**6),
                    ('min_ships',0,10**5),('ship_unlock_month',0,10**6)):
        _integer(s[k],lo,hi,k)
    for key,lo,hi in [('stock',0,10**13),('income',-10**9,10**9),('ship_cost',0,10**9),
                      ('ship_upkeep',0,10**9)]:
        s[key]=_vector(s[key],7,lo,hi,key)
    if not any(s['ship_cost']):
        raise ValueError('cannot price a free ship')
    for key,lo,hi in [('open',0,10000),('sites',0,1),('build_months',1,10000),
                      ('science_income',0,10**9),('lab_science',0,10**9),('science_target',0,10**13)]:
        s[key]=_vector(s[key],3,lo,hi,key)
    for key in ('job_net','build_cost','build_upkeep'):
        if not isinstance(s[key],(tuple,list)) or len(s[key])!=3:
            raise ValueError('three roles required for '+key)
        s[key]=[_vector(row,7,-10**9 if key=='job_net' else 0,10**9,key) for row in s[key]]
    if any(site and not any(cost) for site,cost in zip(s['sites'],s['build_cost'])):
        raise ValueError('unpriced construction')
    return s


def _limits(s):
    release=max(s['ship_unlock_month'],(s['queue_days']+29)//30)
    latest=(30*s['months']-s['travel_days']-s['build_days'])//30
    spacing=(s['build_days']+29)//30
    waves=max(0,(latest-release)//spacing+1)
    cap=s['cap_room']//s['ship_cap']
    return dict(available_groups=s['idle_pops']//100,unpaired_pops=s['idle_pops']%100,
                earliest_start=release,latest_start=latest,spacing=spacing,
                naval_limit=cap,arrival_limit=waves*s['slots'],maximum_new_hulls=min(cap,waves*s['slots']))


def _blocked(s,p):
    """Resource-independent execution gates for a proposed schedule."""
    if any(n<0 or n>limit for n,limit in zip(p[:3],s['open'])):
        return 'vacancies'
    projects=sorted((m,r) for r,m in enumerate(p[3:6]) if m>=0)
    if min(p[3:6]) < -1 or any(not s['sites'][r] for m,r in projects):
        return 'site'
    if len(projects)>s['build_slots']:
        return 'building_slots'
    if sum(p[:3])+len(projects)>s['idle_pops']//100:
        return 'labor'
    free=0
    for start,r in projects:
        if start<free:
            return 'overlapping_builds'
        free=start+s['build_months'][r]
        if free>=s['months']:
            return 'no_productive_month'
    start,batch,n=p[6:]
    if not n:
        return None if (start,batch)==(-1,0) else 'empty_order'
    if n<0 or not 1<=batch<=min(n,s['slots']):
        return 'lanes'
    if n*s['ship_cap']>s['cap_room']:
        return 'naval_capacity'
    if start<0 or 30*start<s['queue_days']:
        return 'queue_busy'
    if start<s['ship_unlock_month']:
        return 'hull_unavailable'
    last=start+(n-1)//batch*((s['build_days']+29)//30)
    if 30*last+s['build_days']+s['travel_days']>30*s['months']:
        return 'late_arrival'
    return None


def _candidates(s,count,seed):
    """Anchors plus reproducible samples, always including the unmodified path."""
    rng=random.Random(seed)
    limits=_limits(s)
    out=[_NONE]
    def anchor(p):
        if not _blocked(s,p) and tuple(p) not in out:
            out.append(tuple(p))
    for r in range(3):
        for j,val in [(r,1),(3+r,0)]:
            p=list(_NONE)
            p[j]=val
            anchor(p)
    for n in (1,s['min_ships'],limits['maximum_new_hulls']):
        b=min(n,s['slots'])
        if b:
            for t in (limits['earliest_start'],limits['latest_start']-(n-1)//b*limits['spacing']):
                anchor((*_NONE[:6],t,b,n))
    while len(out)<count:
        p=list(_NONE)
        free=limits['available_groups']
        order=list(range(6))
        rng.shuffle(order)
        todo=[]
        for j in order:
            if not free:
                break
            r=j%3
            if j<3:
                p[r]=rng.randint(0,min(s['open'][r],free))
                free-=p[r]
            elif s['sites'][r] and len(todo)<s['build_slots'] and rng.randrange(3)!=0:
                todo.append(r)
                free-=1
        start=0
        for r in todo:
            slack=s['months']-1-start-s['build_months'][r]
            if slack>=0:
                delay=rng.choice([0,0,min(1,slack),rng.randint(0,min(12,slack)),rng.randint(0,slack)])
                p[3+r]=start+delay
                start=p[3+r]+s['build_months'][r]
        if limits['maximum_new_hulls'] and rng.randrange(12):
            lanes=min(limits['maximum_new_hulls'],s['slots'])
            b=rng.choice((lanes,1,rng.randint(1,lanes)))
            first=limits['earliest_start']
            last=limits['latest_start']
            cap=min(limits['naval_limit'],b*((last-first)//limits['spacing']+1))
            n=rng.choice((cap,max(1,min(s['min_ships'],cap)),rng.randint(1,cap),rng.randint(1,cap)))
            b=min(n,b)
            last-=(n-1)//b*limits['spacing']
            p[6:]=[rng.choice((first,last,rng.randint(first,last),rng.randint(first,last))),b,n]
        if _blocked(s,p):
            raise AssertionError('invalid generated schedule')
        out.append(tuple(p))
    return np.asarray(out[:count],dtype=np.int64)


def _device(gpu):
    if not gpu:
        return None
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError('CUDA explicitly requested but unavailable')
    return torch


def _batch(s,plans,torch=None):
    """Integer prefixes at all cash boundaries, including t=0 and the deadline."""
    horizon=s['months']
    if torch is None:
        where,stack=np.where,np.stack
        p=plans
        time_axis=np.arange(horizon+1,dtype=np.int64)[None,:]
        index=np.arange(len(p))
        def min_time(a):
            return a.min(axis=1)
    else:
        where,stack=torch.where,torch.stack
        p=torch.as_tensor(plans,dtype=torch.int64,device='cuda')
        time_axis=torch.arange(horizon+1,dtype=torch.int64,device='cuda')[None,:]
        index=torch.arange(len(p),device='cuda')
        def min_time(a):
            return a.amin(dim=1)
    def pos(x):
        return where(x>0,x,0)
    def least(a,b):
        return where(a<b,a,b)
    now=p[:,:3]
    sites=p[:,3:6]
    start,batch,n=(p[:,i:i+1] for i in (6,7,8))
    b=where(batch>0,batch,1)
    step=(s['build_days']+29)//30
    starts=least(n,pos((time_axis-start)//step+1)*b)
    # Sum the positive terms t - launch_month(j) for the completed
    # full batches and the final partial batch separately. A ship pays
    # at the first settlement strictly after launch, also while flying.
    full=n//b
    age=pos(time_axis-start-s['build_days']//30)
    paid=least(full,(age+step-1)//step)
    hull_months=b*(age*paid-paid*(paid-1)//2*step)+(n%b)*pos(age-full*step)
    last=where(n>0,(start+(n-1)//b*step)*30+s['build_days']+s['travel_days'],-1)
    due=[]
    work=[]
    for r in range(3):
        at=sites[:,r:r+1]
        due.append((at>=0)&(time_axis>=at))
        work.append(where(at>=0,pos(time_axis-at-s['build_months'][r]),0))
    workers=(now.sum(1)+(sites>=0).sum(1))*100
    science=[s['science_income'][i]*horizon+
             (now[:,2]*horizon+work[2][:,-1])*s['lab_science'][i] for i in range(3)]
    invalid=n[:,0]*0+horizon+1
    reason=n[:,0]*0-1
    deficit=n[:,0]*0
    end,low=[],[]
    for j in range(7):
        rate=s['income'][j]+sum(now[:,r:r+1]*s['job_net'][r][j] for r in range(3))
        cash=s['stock'][j]+time_axis*rate
        for r in range(3):
            cost=s['build_cost'][r][j]
            flow=s['job_net'][r][j]-s['build_upkeep'][r][j]
            if cost:
                cash=cash-due[r]*cost
            if flow:
                cash=cash+work[r]*flow
        if s['ship_cost'][j]:
            cash=cash-starts*s['ship_cost'][j]
        if s['ship_upkeep'][j]:
            cash=cash-hull_months*s['ship_upkeep'][j]
        earliest=min_time(where(cash<0,time_axis,horizon+1))
        new=earliest<invalid
        deficit=where(new,-cash[index,where(new,earliest,0)],deficit)
        reason=where(new,j,reason)
        invalid=least(invalid,earliest)
        low.append(min_time(cash))
        end.append(cash[:,-1])
    failed=where(invalid>horizon,-1,invalid)
    result=stack([failed,reason,deficit,hull_months[:,-1],last[:,0],workers,n[:,0],*science,*end,*low],1)
    return result if torch is None else result.cpu().numpy()


def _reference(s,p,trace=None):
    """Independent month-by-month event queue. No vector prefix expressions."""
    h=s['months']
    stock=list(s['stock'])
    low=stock[:]
    net=list(s['income'])
    science=[0,0,0]
    work=int(p[2])
    for r,groups in enumerate(p[:3]):
        for j,x in enumerate(s['job_net'][r]):
            net[j]+=int(groups)*x
    yard={}
    starts=[]
    free_day=int(p[6])*30
    for index in range(int(p[8])):
        if index and index%int(p[7])==0:
            free_day=((starts[-1][1]+29)//30)*30
        launch=free_day+s['build_days']
        arrival=launch+s['travel_days']
        starts.append((free_day,launch,arrival))
        yard[free_day//30]=yard.get(free_day//30,0)+1
    upkeep_due={}
    for _,launch,_ in starts:
        first=launch//30+1
        upkeep_due[first]=upkeep_due.get(first,0)+1
    fail=(-1,-1,0)
    maintaining=total=0
    for t in range(h+1):
        if trace is not None:
            opening=stock[:]
            receipts=net[:] if t else [0]*7
        if t:
            maintaining+=upkeep_due.get(t,0)
            total+=maintaining
            for j in range(7):
                stock[j]+=net[j]-maintaining*s['ship_upkeep'][j]
            for i in range(3):
                science[i]+=s['science_income'][i]+work*s['lab_science'][i]
        if trace is not None:
            pre_order=stock[:]
        for r,at in enumerate(p[3:6]):
            if at<0:
                continue
            if at==t:
                for j,x in enumerate(s['build_cost'][r]):
                    stock[j]-=x
            if t==at+s['build_months'][r]:
                for j in range(7):
                    net[j]+=s['job_net'][r][j]-s['build_upkeep'][r][j]
                if r==2:
                    work+=1
        for j in range(7):
            stock[j]-=yard.get(t,0)*s['ship_cost'][j]
            if stock[j]<0 and fail[0]<0:
                fail=t,j,-stock[j]
            low[j]=min(low[j],stock[j])
        if trace is not None and fail[0] in (-1,t):
            trace.append(dict(month=t,opening=opening,operating_net=receipts,
                              ship_upkeep=[maintaining*x for x in s['ship_upkeep']],
                              before_orders=pre_order,ships_requested=yard.get(t,0),
                              due=[a-b for a,b in zip(pre_order,stock)],after_due=stock[:],
                              science=science[:],funded=fail[0]<0))
    workers=(sum(int(i) for i in p[:3])+sum(i>=0 for i in p[3:6]))*100
    return np.asarray([*fail,total,starts[-1][2] if starts else -1,workers,len(starts),
                       *science,*stock,*low],dtype=np.int64)


def _describe(s,p,row):
    p=list(map(int,p))
    values=dict(zip(OUT,map(int,row)))
    result={'plan':dict(zip(PLAN,p)),'failure_month':values['failure_month'],
            'failure_resource':RESOURCES[values['failure_index']] if values['failure_index']>=0 else None,
            'shortfall':values['shortfall'],'feasible':values['failure_month']==-1}
    if not result['feasible']:
        # Never present the rest of an unfunded projection as executed.
        return result
    projects=[]
    for r,start in enumerate(p[3:6]):
        if start>=0:
            finish=start+s['build_months'][r]
            projects.append(dict(role=ROLES[r],start=start,complete=finish,first_income=finish+1,
                                 groups=1,cost=s['build_cost'][r],upkeep=s['build_upkeep'][r]))
    projects.sort(key=lambda x:x['start'])
    n=p[8]
    ships=None
    if n:
        day=p[6]*30
        spacing=((s['build_days']+29)//30)*30
        ships=dict(start_day=day,first_launch_day=day+s['build_days'],
                   first_arrival_day=day+s['build_days']+s['travel_days'],
                   last_arrival_day=values['last_arrival_day'],interval_days=spacing,
                   max_batch=p[7],waves=(n+p[7]-1)//p[7],last_batch=(n-1)%p[7]+1,
                   cap_used=n*s['ship_cap'],cost=[x*n for x in s['ship_cost']],
                   upkeep=[x*values['hull_months'] for x in s['ship_upkeep']])
    research=[values[k] for k in SCIENCE]
    gaps=[max(0,a-b) for a,b in zip(s['science_target'],research)]
    result.update(projects=projects,ship_schedule=ships,arrived=n,workers=values['workers'],
        free_pops=s['idle_pops']-values['workers'],science=research,science_gap=gaps,
        hull_gap=max(0,s['min_ships']-n),goals_met=n>=s['min_ships'] and not any(gaps),
        end=[values['end_'+r] for r in RESOURCES],minimum=[values['low_'+r] for r in RESOURCES])
    return result


def evaluate(scenario,plan,*,gpu=False):
    """A JSON row in PLAN order. -1 denotes an omitted project or ship start."""
    s=_scenario(scenario)
    if isinstance(plan,dict):
        if set(plan)!=set(PLAN):
            raise ValueError('invalid plan names')
        plan=[plan[k] for k in PLAN]
    p=_vector(plan,9,-1,10**5,'plan')
    reason=_blocked(s,p)
    if reason:
        return dict(feasible=False,blocked=reason,plan=dict(zip(PLAN,p)))
    out=_batch(s,np.asarray([p],dtype=np.int64),_device(gpu))[0]
    if not np.array_equal(out,_reference(s,p)):
        raise ArithmeticError('industry path mismatch')
    return _describe(s,p,out)


def ledger(scenario,plan):
    """Return monthly boundaries through the first unpaid bill, inclusive.

    operating_net already subtracts existing and completed building expenses.
    after_due is a *required* balance, not a completed payment if negative.
    """
    result=evaluate(scenario,plan)
    if 'blocked' in result:
        return result
    trace=[]
    p=[result['plan'][k] for k in PLAN]
    _reference(_scenario(scenario),p,trace)
    result['ledger']=trace
    return result


def _rank(s,out):
    ok=np.flatnonzero(out[:,0]<0)
    if not len(ok):
        return None,0
    z=out[ok]
    hull_gap=np.maximum(s['min_ships']-z[:,6],0)
    science_gap=np.maximum(np.asarray(s['science_target'])-z[:,7:10],0).sum(1)
    # Explicit goals first. Do not make up a conversion from research to ships.
    order=np.lexsort((ok,z[:,5],-z[:,OUT.index('end_A')],-z[:,7:10].sum(1),
                      -z[:,6],science_gap,hull_gap))
    return int(ok[order[0]]),int(((hull_gap==0)&(science_gap==0)).sum())


def run(count=65536,gpu=False,*,scenario=None,seed=SEED):
    """Test schedules for one situation. CUDA is explicit, never emulated."""
    _integer(count,1,10**6,'count')
    _integer(seed,0,2**63-1,'seed')
    s=_scenario(example() if scenario is None else scenario)
    torch=_device(gpu)
    start=time.perf_counter()
    plans=_candidates(s,count,seed)
    out=np.empty((count,len(OUT)),dtype=np.int64)
    bad=np.zeros(count,dtype=bool)
    compared=0
    chunk=min(16384,1000000//(s['months']+1))
    for offset in range(0,count,chunk):
        cut=slice(offset,offset+chunk)
        cpu=_batch(s,plans[cut])
        if torch is None:
            out[cut]=cpu
        else:
            out[cut]=_batch(s,plans[cut],torch)
            bad[cut]=(out[cut]!=cpu).any(axis=1)
            compared+=cpu.size
    best,meeting=_rank(s,out)
    failed=np.flatnonzero(out[:,0]>=0)
    ok=count-len(failed)
    witness=None
    if len(failed):
        witness=int(failed[np.argmax(out[failed,0])])
    sample=set(map(int,np.linspace(0,count-1,min(count,32),dtype=np.int64)))
    sample.update(i for i in (witness,best) if i is not None)
    for i in sorted(sample):
        bad[i]|=not np.array_equal(_reference(s,plans[i]),out[i])
    errors=int(bad.sum())
    def explain(i):
        return _describe(s,plans[i],out[i]) if i is not None and not errors else None
    status=('numeric_mismatch' if errors else 'no_solvent_sample' if not ok else
            'sample_meets_goals' if meeting else 'solvent_but_goals_missed')
    return dict(device='CPU' if torch is None else 'CUDA: '+torch.cuda.get_device_name(),status=status,
        count=count,unique_plans=len(np.unique(plans,axis=0)),errors=errors,
        reference_rows=len(sample),reference_fields=len(sample)*len(OUT),compared_fields=compared,
        seed=seed,seconds=round(time.perf_counter()-start,4),assumed_example=scenario is None,
        scenario=s,limits=_limits(s),feasible=ok,meeting_goals=meeting,
        failure_counts={r:int((out[:,1]==i).sum()) for i,r in enumerate(RESOURCES)},
        recommendation=explain(best),unchanged=explain(0),rejected_example=explain(witness),
        assumptions=dict(resources=RESOURCES,units='integer milli',research=list(SCIENCE),roles=list(ROLES),
            target='2250.01.01, horizon counted from a month boundary, 30 days per month',
            sampling='seeded finite candidates with replacement, not global optimization',
            order='solvent only, minimize hull gap then total science gap, maximize arrivals then research then closing alloys, fewer workers',
            labor='one site per role, one shared construction queue, distinct 100-pop groups reserved from month zero',
            production='opening assignments earn at month one, new sites after completion, job_net excludes new building upkeep',
            cash='base net includes existing commitments, income before starts at t>0, full cost on order, no borrowing',
            ships='one design, fixed batch cadence rounded up to months, identical free lanes after queue, full upkeep from settlement strictly after launch',
            limits='no combat, future losses, storage cap, trade orders, migration, tech draw, price changes, or unpriced requirements'))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--count',type=int,default=65536)
    parser.add_argument('--seed',type=int,default=SEED)
    parser.add_argument('--gpu',action='store_true')
    parser.add_argument('--scenario')
    args=parser.parse_args()
    scenario=None
    if args.scenario:
        with open(args.scenario,encoding='utf-8-sig') as f:
            scenario=json.load(f)
    print(json.dumps(run(args.count,args.gpu,scenario=scenario,seed=args.seed),allow_nan=False))
