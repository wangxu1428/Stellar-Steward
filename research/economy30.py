"""Value near-term empire changes and simulate bounded quote-based exchanges."""
from dataclasses import dataclass
from math import isfinite,ceil
from .deficit29 import Pulse,delta


@dataclass(frozen=True)
class Quote:
    ask: float
    bid: float
    can_buy: bool
    can_sell: bool
    impact: float=0.
    lot: float=1.

    def __post_init__(self):
        if not (isfinite(self.ask) and 0<=self.bid<=self.ask and self.ask>0
                and isfinite(self.impact) and self.impact>=0 and isfinite(self.lot) and self.lot>0):
            raise ValueError('Invalid executable quote')

    def cost(self,qty):
        # Input quotes already include fees. Marginal slippage is an optional scenario.
        if not isfinite(qty) or (qty>0 and not self.can_buy) or (qty<0 and not self.can_sell):
            raise ValueError('Order unavailable')
        shift=self.impact*abs(qty)/self.lot/2
        return qty*(self.ask*(1+shift) if qty>0 else self.bid*max(0,1-shift))


def exchange(stock,wallet,quotes,orders,floors=None):
    """One settlement currency. Atomic validation, no self-cross or borrowed inventory."""
    floors=floors or {}
    if not isfinite(wallet) or wallet<0 or any(not isfinite(v) or v<0 for v in
            [*stock.values(),*floors.values()]):
        raise ValueError('Invalid starting balances')
    if 'trade' in orders or 'trade' in stock:
        raise ValueError('Keep settlement currency in the wallet')
    after=dict(stock)
    charges={}
    for key,qty in orders.items():
        charges[key]=quotes[key].cost(qty)
        after[key]=after.get(key,0)+qty
        if after[key]<floors.get(key,0):
            raise ValueError('Insufficient free inventory')
    end=wallet-sum(charges.values())
    if end<0:
        raise ValueError('Insufficient funding')
    return after,end,charges


def swap(stock,wallet,quotes,source,target,quantity,floor=0):
    """Smallest whole-unit sale financing the purchase after using free trade balance."""
    if source==target or not isfinite(quantity) or quantity<=0 or not isfinite(floor) or floor<0:
        raise ValueError('Expected distinct resources and a positive quantity')
    need=quotes[target].cost(quantity)-wallet
    if need<=0:
        return {target:quantity}
    q=quotes[source]
    hi=int(stock.get(source,0)-floor)
    if q.impact:
        hi=min(hi,ceil(q.lot/q.impact))
    if hi<1 or -q.cost(-hi)<need:
        raise ValueError('Cannot fund this order from available surplus')
    lo=1
    while lo<hi:
        mid=(lo+hi)//2
        if -q.cost(-mid)>=need:
            hi=mid
        else:
            lo=mid+1
    return {source:-lo,target:quantity}


def price_changes(old,new,weights):
    """Delta of effective monthly contributions at constant marginal values.
    Caller supplies unmodified exposed flows so existing penalties are not applied twice.
    """
    def values(row):
        size,used,cap,stability=[row[k] for k in ('size','used','cap','stability')]
        if not (0<=stability<=100 and cap>0 and used>=0 and size>=0):
            raise ValueError('Unsupported empire state')
        excess=max(0,size-100)*row.get('size_effect',1)
        if excess<0:
            raise ValueError('Invalid size effect')
        ship=max(0,used/cap-1)*row.get('overcap_effect',1)
        jobs=(stability-50)*(.006 if stability>=50 else .01)
        return dict(science=row['science']/(1+.002*excess),
                    traditions=row['unity']/(1+.002*excess),
                    agenda=row['agenda']/(1+.001*excess),
                    fleet=row['fleet_value'],ship_cost=-row['ship_upkeep']*(1+ship),
                    output=row['exposed_output']*(1+jobs))
    a,b=values(old),values(new)
    if set(weights)!=set(a) or any(not isfinite(x) or x<0 for x in weights.values()):
        raise ValueError('Explicitly value each dimension, including intentional zeroes')
    terms={k:(b[k]-a[k])*weights[k] for k in a}
    return dict(terms=terms,change=sum(terms.values()))


def project(table,resource,option,exposure,start,stock,wallet,months):
    """Replay an active situation. Flows include the chosen approach and all inputs.
    Exposure gives signed marginal value per unit of each modifier, excluding any
    effect already in the inventory ledger. An absent exposure is reported as unknown.
    """
    from .rules30 import effects
    if not 0<start<100 or not isfinite(stock+wallet) or min(stock,wallet)<0:
        raise ValueError('Expected an active situation and valid inventory')
    progress=start
    unknown=set()
    rows=[]
    for month in months:
        if progress==100:
            break
        active=progress is not None
        mods=effects(table,resource,progress,option) if active else ({},{})
        unknown.update(key for part in mods for key in part if key not in exposure)
        gains,penalties=[sum(v*exposure.get(k,0.) for k,v in part.items()) for part in mods[::-1]]
        order=month.get('order',0)
        cost=month['quote'].cost(order) if order else 0.
        if stock+order<0 or wallet<cost:
            raise ValueError('Order exceeds available inventory or wallet')
        wallet-=cost
        income,expense=month['income'],month['expense']
        end=stock+order+income-expense
        stock=max(end,0.)
        before=progress
        if progress==0:
            progress=None
        elif active:
            progress=max(0,min(100,progress+float(delta(Pulse(stock,income,expense)))))
        rows.append(dict(start=before,end=progress,stock=stock,wallet=wallet,unserved=max(-end,0.),
                         benefit=gains,penalty=penalties,trade_cost=cost,
                         recovery_cost=month.get('recovery_cost',0)))
        if progress is None:
            break
    return dict(months=rows,unpriced=sorted(unknown),default=progress==100,
                cleared=progress is None,at_zero=progress==0,
                net_trade_spend=sum(x['trade_cost'] for x in rows),
                restoration=sum(x['recovery_cost'] for x in rows),
                forgone_supply=sum(x['unserved'] for x in rows),
                modifier_value=sum(x['benefit']+x['penalty'] for x in rows))
