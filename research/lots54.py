"""Single-resource invoice hypotheses, scored against independent gross quantity counters."""
import torch
from .joint54 import S,KEYS
from .ledger54 import BASE,direction

LOT=(100,100,100,50,25)


def infer(cost,p,q,lots):
    """Compatible whole base lots. 2% is a sensitivity band, not a game fee."""
    cash=cost.abs()*100
    lo=torch.minimum(p,q)*98*lots
    hi=torch.maximum(p,q)*102*lots
    lower=(cash+hi-1)//hi.clamp_min(1)
    upper=cash//lo.clamp_min(1)
    keep=(lower==upper)&(lower>0)&(lo>0)
    return torch.where(keep,lower*lots*cost.sign(),0)


def validate(a,v,price):
    # Positive cost is a purchase. Do not read bought/sold counters until scoring.
    stock=a[...,:8]
    delta=stock[:,1:]-stock[:,:-1]-a[:,1:,:,8:16]
    cost=-delta[...,6:7]
    buy,sell=price.chunk(2,dim=-1)
    mid=buy+sell
    ref=price.new_tensor([BASE[k]*2*S for k in KEYS[:5]])
    start,end=mid[:,:-1],mid[:,1:]
    signal=(end>torch.maximum(start,ref)+2).long()-(end<torch.minimum(start,ref)-2).long()
    signal=torch.where((start>0)&(end>0),signal,0)
    only=(signal!=0).sum(-1,keepdim=True)==1
    # A weaker alternative if all quotes are relaxing towards base.
    fallback=((signal==0).all(-1,keepdim=True)&(delta[...,:5]*cost.sign()>S))
    unique=fallback&(fallback.sum(-1,keepdim=True)==1)
    eligible=(stock[:,1:,:,6:7]>0)&(cost.abs()>S)
    prices=torch.where(cost>0,buy[:,:-1],sell[:,:-1])
    later=torch.where(cost>0,buy[:,1:],sell[:,1:])
    amount=infer(cost,prices,later,price.new_tensor(LOT))
    bought,sold=torch.diff(v,dim=1).chunk(2,dim=-1)
    true=bought-sold
    def stats(mask):
        mask=mask&eligible
        called=mask&(amount!=0)
        return dict(eligible=int(mask.sum()),called=int(called.sum()),
                    exact=int((called&(true==amount*S)).sum()),
                    false_alarm=int((called&(true==0)).sum()))
    return dict(directed=stats(only&(signal==cost.sign())),fallback=stats(unique))


def candidates(data):
    keys=data['keys']
    results=[]
    for i,year,k,residual,_ in data['cases']:
        if k!='trade':
            continue
        row=data['panels'][i]
        before,after=row['prices']
        changed={item:direction(before.get(item),after.get(item),BASE[item]) for item in KEYS[:5]}
        items=[item for item in changed if changed[item]]
        method='directed'
        if not items:
            items=[]
            for item in changed:
                x,y,z=row['values'][keys.index(item)][4:]
                if (y-x-z)*(-1 if residual>0 else 1)>S:
                    items.append(item)
            method='fallback'
        if len(items)!=1:
            continue
        item=items[0]
        if changed[item]*residual>0 or item not in before or item not in after:
            continue
        side=int(residual>0)
        qty=int(infer(*map(torch.tensor,(-residual,before[item][side],after[item][side],LOT[KEYS.index(item)]))))
        if not qty:
            continue
        x,y,z=row['values'][keys.index(item)][4:]
        results.append(dict(panel=i,source=method,item=item,quantity=qty,
                            remaining_gap=(y-x-z-qty*S)/S if y else None,at_floor=y==0))
    return results
