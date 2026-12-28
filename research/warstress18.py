"""Alternative synthetic 18-month campaign stress test, separate from war17.

python -B -m research.warstress18 --backend cuda --frozen robust18 --out warstress18

All coefficients below are hypotheses, not engine constants. Fleets use
continuous equivalent power; a ship-equivalent costs 92 alloys. Three months
of delivery lag, fractional dock throughput, and explicit repair costs compete
for stock. 'Trade' stands for contracted supply with a price-indexed discount,
not an observed market order. There is no diplomacy, live target selection or
native fleet AI. The independent planner knows this objective, not future shocks.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

if __package__:
    from . import robust18 as r,war17
else:
    import robust18 as r,war17

BELIEFS=((.85,.78,1.10),(1.,1.,1.),(1.16,1.23,.85))
HORIZON=18


def shock(xp,n,seed):
    """Hidden enemy pressure, attrition and supply yield; shared by all actions."""
    rng=np.random.default_rng(seed)
    return tuple(xp.asarray(rng.uniform(lo,hi,(n,1))) for lo,hi in
                 ((.73,1.31),(.68,1.42),(.70,1.16)))


def simulate(xp,x,shock=(1.,1.,1.)):
    """Score the eight original feasible choices in one vectorized campaign."""
    legal=r.legal(xp,'war17',x)
    own,enemy,alloy,ai,energy,ei,maint,docks,mega,repair,target,price,people,ready,fatigue,dist=(
        col[:,None] for col in x.astype(xp.float64).T)
    if (own<=0).any() or (enemy<=0).any() or (target<0).any():
        raise ValueError('Nonpositive forces or negative target value')
    pressure,attrition,supply=shock
    def row(*a):
        return xp.asarray(a,dtype=xp.float64)[None,:]
    # hold, attack, repair, reinforce, blockade, mobilize, trade, delay
    commit=row(.26,.92,.14,.44,.70,.68,.23,.10)
    assault=row(.14,1.,.07,.48,.13,.78,.12,.04)
    guard=row(1.,.19,.48,.78,.24,.55,.72,.39)
    yard=row(0,.08,.02,1.,.12,.40,0,0)
    repair_rate=row(.15,.02,1.,.18,.04,.08,.06,.12)
    blockade=row(0,0,0,0,1,0,0,0)
    mobilize=row(0,0,0,0,0,1,0,0)
    contract=row(0,0,0,0,0,0,1,0)
    empty=xp.zeros_like(legal,dtype=xp.float64)
    stock=alloy+empty
    cash=energy+empty
    active=own*ready+empty
    damaged=own*(1-ready)+empty
    foe=enemy*pressure+empty
    queue=[empty]*3
    delivered=losses=front=security=interdiction=opportunity=reserve=empty
    two_contacts=empty
    for month in range(HORIZON):
        arrival=queue.pop(0)
        active=active+arrival
        delivered=delivered+arrival
        stock=stock+ai*supply
        cash=cash+ei*supply
        bill=maint*(.65+.52*commit)+active*.025+mobilize*3+contract*2
        paid=xp.minimum(cash,bill)
        cash=cash-paid
        material=maint*(.42+.38*commit)*(1-contract*.30/xp.maximum(1.,price))
        used=xp.minimum(stock,material)
        stock=stock-used
        logistics=xp.minimum(paid/xp.maximum(.01,bill),used/xp.maximum(.01,material))
        fixed=xp.minimum(damaged,own*repair*repair_rate)
        fixed=xp.minimum(fixed,xp.minimum(stock/4,cash/2))
        stock=stock-fixed*4
        cash=cash-fixed*2
        damaged=damaged-fixed
        active=active+fixed
        # Avoid ordering after the last useful delivery date.
        builds=xp.minimum(stock/92.,docks*(1+2.5*mega)*.42*yard) if month<15 else empty
        stock=xp.maximum(0.,stock-builds*92.)
        queue.append(builds)
        effective=active*(.42+.58*logistics)*(1+.24*people*mobilize)/(1+.08*dist*commit)
        ratio=effective/(effective+foe*(1+.3*fatigue)+1.)
        # Escorting an interdiction force reduces both local defense and
        # available attack opportunities. Lost ships no longer fight next month.
        casualties=active*commit*attrition*(.006+.032*(1-ratio))*(1+.2*blockade)
        active=xp.maximum(0.,active-casualties)
        losses=losses+casualties
        foe=xp.maximum(0.,foe-effective*assault*ratio*.047)
        front=front+assault*ratio**2*6.5
        security=security+guard*ratio*1.6
        # One successful interception denies supply. Keep the stricter
        # two-contact hypothesis for sensitivity analysis, not selection.
        denial=blockade*target*ratio*7.8
        interdiction=interdiction+denial
        two_contacts=two_contacts+denial*ratio
        opportunity=opportunity+blockade*(.16+.43*(1-ratio)+.045*dist)+mobilize*.24
        reserve=reserve+(.30*xp.maximum(0.,1-stock/184.)+
                         .25*xp.maximum(0.,1-cash/xp.maximum(1.,maint*6))+.90*(1-logistics))
    battle_cost=52*losses/own
    net_spend=.006*(alloy+ai*supply*HORIZON-stock)+.003*(energy+ei*supply*HORIZON-cash)
    remaining=14*(active-own*ready)/own
    score=front+security+interdiction+remaining-opportunity-battle_cost-net_spend-reserve
    return dict(utility=xp.where(legal,score,-xp.inf),losses=losses,delivered=delivered,
                stock=stock,energy=cash,reserve_penalty=reserve,interdiction=interdiction,
                opportunity=opportunity,active=active,net_spend=net_spend,two_contacts=two_contacts)


def plan(xp,x):
    """Choose using only fixed prior scenarios and the opening state."""
    return sum(simulate(xp,x,prior)['utility'] for prior in BELIEFS).argmax(1)


def _share(xp,actions):
    ids=r._host(xp,actions)
    return dict(zip(war17.NAMES,np.bincount(ids,minlength=len(war17.NAMES)).tolist()))


def paired(xp,frozen,n,seed,hard):
    x,y,_=war17.sample(xp,n,seed,shift=hard)
    ids=xp.arange(n)
    eligible=r.legal(xp,'war17',x)
    always=xp.where(eligible[:,4],4,0)
    learned=r.predict(xp,frozen,x)
    chosen=plan(xp,x)
    future=shock(xp,n,seed+1)
    actual=simulate(xp,x,future)
    oracle=actual['utility'].max(1)
    def record(actions):
        selected={k:v[ids,actions] for k,v in actual.items()}
        utility=selected['utility']
        if not xp.isfinite(utility).all():
            raise ArithmeticError('Illegal choice')
        return dict(actions=_share(xp,actions),
                    original_utility=float(y[ids,actions].mean()),
                    revised_means={k:float(v.mean()) for k,v in selected.items()},
                    regret=float((oracle-utility).mean()),
                    tail_regret=float(xp.sort(oracle-utility)[-max(1,n//20):].mean()))
    tested={'blockade_if_legal_else_hold':always,'frozen':learned,'revised':chosen}
    comparisons={}
    for name,picks in tested.items():
        if name=='revised':
            continue
        diff=actual['utility'][ids,chosen]-actual['utility'][ids,picks]
        comparisons[name]=dict(mean_gain=float(diff.mean()),wins=int((diff>0).sum()),
                               losses=int((diff<0).sum()),ties=int((diff==0).sum()))
    control={}
    for value in (.25,1.25):
        clone=x.copy()
        clone[:,10]=value
        counter=plan(xp,clone)
        old=r.predict(xp,frozen,clone)
        control[str(value)]=dict(revised_blockades=int((counter==4).sum()),
                                 frozen_blockades=int((old==4).sum()))
    # Hold physical outcomes fixed. Compare current target weighting against a
    # constant target and against removing the escort opportunity penalty.
    legal_block=eligible[:,4]
    target=x[:,10]
    resolved=actual['utility'].copy()
    resolved[:,4]+=actual['interdiction'][:,4]*(1/target-1)
    constant=int((resolved.argmax(1)==4).sum())
    resolved=actual['utility'].copy()
    resolved[:,4]+=actual['opportunity'][:,4]
    no_cost=int((resolved.argmax(1)==4).sum())
    resolved=actual['utility']-actual['interdiction']+actual['two_contacts']
    stricter=int((resolved.argmax(1)==4).sum())
    return dict(seed=seed,shock_seed=seed+1,cases=n,legal_blockades=int(legal_block.sum()),
                original_best_actions=_share(xp,y.argmax(1)),revised_best_actions=_share(xp,actual['utility'].argmax(1)),
                oracle_mean=float(oracle.mean()),constant_target_best_blockades=constant,
                no_escort_cost_best_blockades=no_cost,two_contacts_best_blockades=stricter,
                paired=comparisons,matched_target_control=control,
                policies={name:record(a) for name,a in tested.items()})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backend',choices=('cuda','cpu'),default='cuda')
    p.add_argument('--frozen',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cases',type=int,default=16384)
    args=p.parse_args()
    if args.cases<1:
        p.error('Expected positive cases')
    xp=np
    device='CPU'
    if args.backend=='cuda':
        import cupy as xp
        device=xp.cuda.runtime.getDeviceProperties(xp.cuda.Device().id)['name']
        if isinstance(device,bytes):
            device=device.decode()
    src=args.frozen/'war17.npz'
    sha=hashlib.sha256(src.read_bytes()).hexdigest()
    receipt=json.loads((args.frozen/'summary.json').read_text('utf8'))
    if receipt['domains']['war17']['sha256']!=sha:
        raise ValueError('Frozen checkpoint changed')
    frozen=r.load(xp,'war17',src)
    report=dict(source='synthetic alternative objective',deployed=False,backend=args.backend,device=device,
                frozen_sha256=sha,prior_scenarios=BELIEFS,months=HORIZON,
                limits='Continuous fleets, synthetic costs and payoffs. Revised planner knows the revised objective.',
                normal=paired(xp,frozen,args.cases,18371,False),
                hard=paired(xp,frozen,args.cases,18381,True))
    payload=json.dumps(report,allow_nan=False)
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/'summary.json').write_text(payload+'\n',encoding='utf8')
    print(payload)


if __name__=='__main__':
    main()
