"""A short-horizon, no-trade replacement test. No displayed combat power.

Only frozen inputs are used. A deadline taken from a later contact is an
after-action sensitivity, not information that a player had at the start.
All resources use industry14's MEFACTG milli-units. Slots, ship design,
construction time, movement, upkeep and no other spending are assumptions.
"""
from __future__ import annotations
from decimal import Decimal, ROUND_FLOOR
from . import industry14 as model


def _milli(value):
    n=Decimal(str(value))
    if not n.is_finite():raise ValueError('Missing inventory or flow')
    return int((1000*n).to_integral_value(rounding=ROUND_FLOOR))


def anchor(snapshot, fleet, progress, *, months, lanes=None, backlog=0, travel=60):
    """An illustrative 110-alloy, 5-capacity corvette at base build time.

    No claim of a legal design, empty slots, free pops or a correct counter.
    No added jobs, production or trades. Base hull upkeep is a price scenario.
    """
    if not snapshot['date']==fleet['date']==progress['date']:
        raise ValueError('Require exactly simultaneous inputs')
    built=progress['base_shipyard_slots']
    if lanes is None:lanes=built
    if type(built) is not int or not 0<=lanes<=built:
        raise ValueError('Insufficient observed yards')
    names=('minerals','energy','food','alloys','rare_crystals','trade','consumer_goods')
    def amounts(k):return [_milli(snapshot['resources'][r][k]) for r in names]
    if any(type(fleet[r]) is not int or fleet[r]<0 for r in ('naval_cap','naval_used')):
        raise ValueError('Missing capacity')
    space=max(0,fleet['naval_cap']-fleet['naval_used'])
    def zeros():return [[0]*7 for _ in range(3)]
    s=dict(months=months,stock=amounts('stock'),income=amounts('net'),
           science_income=[_milli(fleet[r]) for r in model.SCIENCE],idle_pops=0,
           open=[0]*3,sites=[0]*3,build_slots=0,job_net=zeros(),lab_science=[0]*3,
           build_cost=zeros(),build_upkeep=zeros(),build_months=[1]*3,
           slots=lanes,cap_room=space,ship_cap=5,ship_cost=[0,0,0,110000,0,0,0],
           ship_upkeep=[0,1000,0,500,0,1000,0],build_days=60,
           queue_days=backlog,travel_days=travel,min_ships=space//5)
    return model._scenario(s)


def envelope(scenario,deadline):
    """Exact maximum within the fixed, identical-ship assumption.

    With nonnegative costs and no income from ships, moving a start later
    weakly reduces every cumulative bill and never consumes more capacity.
    The latest feasible multiset of starts is therefore cash-dominant. Work
    backwards from arrival and fund starts in monthly order. No borrowing.
    """
    s=model._scenario(scenario)
    if type(deadline) is not int or not 0<=deadline<=30*s['months']:
        raise ValueError('Bad availability window')
    first=max((s['queue_days']+29)//30,s['ship_unlock_month'])
    last=(deadline-s['travel_days']-s['build_days'])//30
    spacing=(s['build_days']+29)//30
    capacity=s['cap_room']//s['ship_cap']
    by_time=s['slots']*max(0,1+(last-first)//spacing)
    def attempt(n):
        if n and not s['slots']:raise ValueError('No lanes')
        remaining=n
        batches={}
        start=last
        while remaining:
            count=min(remaining,s['slots'])
            batches[start]=count
            start-=spacing
            remaining-=count
        stock=s['stock'][:]
        active=0
        for m in range(deadline//30+1):
            if m:
                active+=batches.get(m-1-s['build_days']//30,0)
            for j,resource in enumerate(model.RESOURCES):
                if m:
                    stock[j]+=s['income'][j]-active*s['ship_upkeep'][j]
                stock[j]-=batches.get(m,0)*s['ship_cost'][j]
                if stock[j]<0:
                    return dict(feasible=False,month=m,resource=resource,shortfall=-stock[j])
        return dict(feasible=True,paid=[dict(day=30*m,ships=batches[m],
                    arrives=30*m+s['build_days']+s['travel_days']) for m in sorted(batches)],closing=stock)
    ceiling=min(capacity,by_time)
    lo,hi=-1,ceiling+1
    while hi-lo>1:
        mid=(lo+hi)//2
        if attempt(mid)['feasible']:lo=mid
        else:hi=mid
    return dict(window_days=deadline,ship_cap=capacity,arrival_cap=by_time,
                max_arrivals=lo if lo>=0 else None,
                baseline_cash_ok=lo>=0,schedule=attempt(max(0,lo)),
                first_failed_bill=attempt(lo+1) if lo<ceiling else None)
