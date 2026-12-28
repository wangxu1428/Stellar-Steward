"""Twelve-month synthetic scheduling stress test with hard vacancy accounting.

python -B -m research.popstress18 --backend cuda --frozen robust18 --out popstress18

Opening worlds come from pop17. Integer idle workers take one vacancy permanently
in this window. A transfer and its destination posting settle together. Supplies
are monthly flows, not actual stockpile events. Movement fees and utilities are
synthetic common units. No game commands, real pop IDs, births or military orders.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
if __package__:
    from . import robust18 as r,pop17
else:
    import robust18 as r,pop17

H=12
# The frozen policy outputs a destination but no migration occupation. Offer
# the same choice of destination jobs to all policies; first 18 are transfers.
JOBS=tuple((s,t,k) for s,t in r.MOVES for k in range(3))+tuple(
    (w,w,k) for w in range(3) for k in range(3))


def scenario(xp,n,seed,hard):
    x,_,_=pop17.sample(xp,n,seed,shift=hard)
    w=x[:,:30].reshape(-1,3,10).astype(xp.float64)
    pop=xp.rint(w[:,:,0]).astype(xp.int32)
    rng=np.random.default_rng(seed+1)
    def integer(lo,hi):
        return xp.asarray(rng.integers(lo,hi,(n,3),dtype=np.int32))
    idle=xp.minimum(pop-1,integer(0,5))
    release=xp.zeros((H,n,3),dtype=xp.int32)
    release[4]=integer(0,2)
    release[8]=integer(0,2)
    closed=xp.zeros((H,n,3),dtype=bool)
    closed[2:6]=xp.asarray(rng.random((n,3))<(.55 if hard else .18))
    closed[8:11]=xp.asarray(rng.random((n,3))<(.70 if hard else .23))
    return dict(world=w,pop=pop,idle=idle,slots=xp.floor(w[:,:,3]).astype(xp.int32),
                capacity=pop+xp.floor(w[:,:,2]).astype(xp.int32),release=release,
                closed=closed,war=x[:,30].astype(xp.float64),target=x[:,31].astype(xp.float64),
                ore=xp.maximum(0.,1.4-w[:,:,7]*1.65),cash=integer(6,31)[:,0].astype(xp.float64),
                fee=xp.asarray(rng.uniform(5.,16. if hard else 11.,(n,1))))


def _supply(xp,made,need,links):
    """Local absorption first; 90% of routed excess reaches open worlds."""
    local=xp.minimum(made,need)
    spare=((made-local)*links).sum(2,keepdims=True)
    shortage=(need-local)*links
    demand=shortage.sum(2,keepdims=True)
    incoming=shortage*xp.minimum(1.,.9*spare/xp.maximum(1.e-12,demand))
    return local+incoming,incoming.sum(2)


def flow(xp,d,pop,work,blocked):
    """Return monthly utility, mineral and food imports for each allocation."""
    world=d['world'][:,None,:,:]
    hab=world[:,:,:,1]
    links=~blocked[:,None,:]
    farms,industry,labs=work.transpose(3,0,1,2)
    grain=farms*hab*4
    demand=pop*.38*xp.maximum(.5,1+world[:,:,:,5]*.35)
    food,food_in=_supply(xp,grain,demand,links)
    metal,ore_in=_supply(xp,d['ore'][:,None,:],industry*2.,links)
    # Imports are counted once in consumed resources, never as new production.
    alloys=metal*hab*(1.3+d['war'][:,None,None]+.18*world[:,:,:,8])
    science=labs*hab*world[:,:,:,9]*(2+4*d['target'][:,None,None])
    upkeep=work.sum(3)*(.22+.52*(1-hab))
    utility=(alloys+science-upkeep-1.6*(demand-food)).sum(2)
    return utility,ore_in,food_in


def _actions(xp):
    a=xp.asarray(JOBS,dtype=xp.int32)
    source,dest,role=a.T
    eye=xp.eye(3,dtype=xp.int32)
    change=eye[dest]-eye[source]
    posted=eye[dest,:,None]*eye[role,None,:]
    return source,dest,change,posted


def run(xp,d,mode,model=None):
    """Use only present flows to act. Remeasure each transfer in later months."""
    if mode not in ('frozen','guarded','planned') or (mode!='planned' and model is None):
        raise ValueError('Unknown or missing policy')
    n=len(d['pop'])
    rows=xp.arange(n)
    pop,idle,slots,cash=(d[k].copy() for k in ('pop','idle','slots','cash'))
    resident_jobs=pop-idle
    opened=slots.copy()
    work=xp.zeros((n,3,3),dtype=xp.int32)
    src,dst,change,posted=_actions(xp)
    moving=src!=dst
    world=d['world']
    expense=d['fee']*(1.4-.4*world[:,dst,1])*moving
    last=xp.full((n,3,3),-H,dtype=xp.int32)
    result={k:xp.zeros(n,dtype=xp.float64) for k in
            ('utility','moves','hires','reversals','fees','ore_imports','food_imports','idle_months')}
    result['monthly_moves']=[]
    history=xp.zeros((n,H),dtype=xp.int32)
    transfers=xp.zeros((n,H),dtype=bool)
    balance=xp.zeros((n,H),dtype=xp.float64)
    payback=xp.zeros((n,H),dtype=xp.int32)
    failures=xp.zeros(n,dtype=bool)
    for month in range(H):
        closed=d['closed'][month]
        slots+=d['release'][month]
        opened+=d['release'][month]
        cash+=2.
        state=world.copy()
        state[:,:,0]=pop
        state[:,:,2]=d['capacity']-pop
        state[:,:,3]=slots
        x=xp.concatenate((state.reshape(n,30),d['war'][:,None],d['target'][:,None]),axis=1)
        valid=r.legal(xp,'pop17',x)
        legal=xp.concatenate((xp.repeat(valid[:,:6],3,axis=1),valid[:,6:]),axis=1)
        reverse=(month-last[:,dst,src]<=4)&moving
        blocked=(closed[:,src]|closed[:,dst])&moving
        legal &= (idle[:,src]>0)&(slots[:,dst]>0)&(expense<=cash[:,None])&~blocked
        before=flow(xp,d,pop[:,None],work[:,None],closed)[0]
        proposals=flow(xp,d,pop[:,None]+change,work[:,None]+posted,closed)[0]
        marginal=proposals-before
        value=(H-month)*marginal-expense
        if mode!='frozen':
            # A free local hire must be considered before importing labour.
            legal &= (value>0)&~reverse&(~moving|(idle[:,dst]==0))
        if mode=='planned':
            rank=value
        else:
            priorities=r.scores(xp,model,x)
            # The six migration outputs lack a job type. Resolve it with the
            # same one-step local utility for both frozen and guarded variants.
            rank=xp.concatenate((xp.repeat(priorities[:,:6],3,axis=1),priorities[:,6:]),axis=1)
            options=proposals[:,:18].reshape(n,6,3)
            legal[:,:18]&=(options==options.max(2,keepdims=True)).reshape(n,18)
        chosen=xp.where(legal,rank,-xp.inf).argmax(1)
        accepted=legal.any(1)
        move=moving[chosen]&accepted
        s,t=src[chosen],dst[chosen]
        cost=expense[rows,chosen]*accepted
        cash-=cost
        pop+=change[chosen]*accepted[:,None]
        slots[rows,t]-=accepted
        idle[rows,s]-=accepted
        work+=posted[chosen]*accepted[:,None,None]
        last[rows,s,t]=xp.where(move,month,last[rows,s,t])
        failures |= ((pop.sum(1)!=d['pop'].sum(1))|(pop>d['capacity']).any(1)|
                     (pop!=resident_jobs+idle+work.sum(2)).any(1)|(slots<0).any(1)|
                     (slots+work.sum(2)!=opened).any(1)|(idle<0).any(1)|
                     (cash<0)|(move&blocked[rows,chosen]))
        realized,ore,food=flow(xp,d,pop[:,None],work[:,None],closed)
        result['utility']+=realized[:,0]-cost
        result['moves']+=move
        result['hires']+=accepted
        result['fees']+=cost
        result['reversals']+=move&reverse[rows,chosen]
        result['ore_imports']+=ore[:,0]
        result['food_imports']+=food[:,0]
        result['idle_months']+=idle.sum(1)
        result['monthly_moves'].append(int(move.sum()))
        history[:,month]=chosen
        transfers[:,month]=move
        balance[:,month]=-cost
        # Ex-post marginal payback, holding the remaining assignments fixed.
        # Remove one posted migrant at a time and return it to the origin.
        # This diagnostic never enters a later recommendation.
        active=transfers[:,:month+1]
        actions=history[:,:month+1]
        without=flow(xp,d,pop[:,None]-change[actions]*active[:,:,None],
                     work[:,None]-posted[actions]*active[:,:,None,None],closed)[0]
        net=balance[:,:month+1]
        net+=(realized-without)*active
        delay=payback[:,:month+1]
        delay[:]=xp.where(active&(delay==0)&(net>=0),month+1-xp.arange(month+1),delay)
    if failures.any():
        raise ArithmeticError('Transfer, population, capacity, funding or vacancy invariant failed')
    result.update(pop=pop,slots=slots,idle=idle,paid=(payback>0).sum(1),
                  paid_months=payback.sum(1),underwater=((balance<0)&transfers).sum(1))
    return result


def summary(a):
    paid=int(a['paid'].sum())
    total=int(a['moves'].sum())
    return dict(mean_utility=float(a['utility'].mean()),moves=total,hires=int(a['hires'].sum()),
                reversals=int(a['reversals'].sum()),paid=paid,closing_loss=int(a['underwater'].sum()),
                paid_fraction=paid/total if total else None,
                mean_months_when_paid=float(a['paid_months'].sum())/paid if paid else None,
                monthly_moves=a['monthly_moves'],mean_fee=float(a['fees'].mean()),
                mean_idle_months=float(a['idle_months'].mean()),
                ore_imports=float(a['ore_imports'].mean()),food_imports=float(a['food_imports'].mean()))


def compare(xp,model,n,seed,hard):
    d=scenario(xp,n,seed,hard)
    runs={k:run(xp,d,k,model) for k in ('frozen','guarded','planned')}
    pairs={}
    for base in ('frozen','guarded'):
        change=runs['planned']['utility']-runs[base]['utility']
        pairs[base]=dict(gain=float(change.mean()),wins=int((change>1.e-8).sum()),
                         losses=int((change< -1.e-8).sum()),ties=int((xp.abs(change)<=1.e-8).sum()))
    return dict(seed=seed,cases=n,months=H,policies={k:summary(a) for k,a in runs.items()},
                planned_vs=pairs,closed_world_months=int(d['closed'].sum()),invariant_failures=0)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backend',choices=('cuda','cpu'),default='cuda')
    p.add_argument('--frozen',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cases',type=int,default=8192)
    args=p.parse_args()
    if args.cases<1:
        p.error('Need a positive case count')
    xp=np
    device='CPU'
    if args.backend=='cuda':
        import cupy as xp
        device=xp.cuda.runtime.getDeviceProperties(xp.cuda.Device().id)['name']
        if isinstance(device,bytes):
            device=device.decode()
    src=args.frozen/'pop17.npz'
    sha=hashlib.sha256(src.read_bytes()).hexdigest()
    receipt=json.loads((args.frozen/'summary.json').read_text('utf8'))
    if receipt['domains']['pop17']['sha256']!=sha:
        raise ValueError('Frozen checkpoint changed')
    model=r.load(xp,'pop17',src)
    report=dict(source='synthetic',deployed=False,backend=args.backend,device=device,
                frozen_sha256=sha,normal=compare(xp,model,args.cases,18410,False),
                hard=compare(xp,model,args.cases,18420,True),
                limits='Single hires, fixed population, persistent jobs, fee in utility units. '
                       'Payback is marginal versus no transfer with subsequent postings held fixed.')
    payload=json.dumps(report,allow_nan=False)
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/'summary.json').write_text(payload+'\n',encoding='utf8')
    print(payload)


if __name__=='__main__':
    main()
