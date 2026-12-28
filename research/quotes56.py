"""A fixed-point depth curve. Calibration comes from passive opening-market observations."""
import torch
from .production56 import S

LOT=(100,100,100,50,25)
ALL_LOTS=LOT+(10,10,10,5,5,5)
HIGH=2*S
LOW=6*S//10
FLOOR=-80*S
CEILING=400*S


def upwards(x,n,step,limit):
    # Sum the n pre-fill prices of one monotone segment with a plateau.
    active=n.minimum(((limit-x+step-1)//step).clamp_min(0))
    area=active*x+step*(active*(active-1)//2)+(n-active)*limit
    return area,(x+n*step).clamp_max(limit)


def walk(level,lots,*,fractional=False):
    """Return gross value before fees and terminal deviation. Lots are signed."""
    # At zero the direction of travel selects the branch. The first leg
    # stops as it crosses zero. The second stops at the relevant price cap.
    positive=lots>=0
    start=torch.where(positive,level,-level)
    n=lots.abs()
    first=torch.where(positive,LOW,HIGH)
    last=torch.where(positive,HIGH,LOW)
    limit=torch.where(positive,CEILING,-FLOOR)
    initial=n.minimum(((-start+first-1)//first).clamp_min(0))
    first_area=initial*start+first*(initial*(initial-1)//2)
    pivot=start+initial*first
    if fractional:
        # Price each lot at entry, but split its *impact* at the reference
        # price. Keep the original integral rule for the sealed v2 forecast.
        to_par=(-start*S)//first
        pivot=torch.where((start<0)&(pivot>0),(initial*S-to_par)*last//S,pivot)
    tail,end=upwards(pivot,n-initial,last,limit)
    gross=n*(100*S)+torch.where(positive,first_area+tail,-first_area-tail)
    return gross,torch.where(positive,end,-end)


def order(level,lots,fee,lot_size=None):
    """Cash delta, inventory delta and final deviation. Positive lots are purchases."""
    base,result=walk(level,lots)
    direction=lots.sign()
    value=base*(100+direction*fee)//100
    if lot_size is None:
        lot_size=level.new_tensor(ALL_LOTS[:level.size(-1)])*S
    return -direction*value,lots*lot_size,result


def fees(quote):
    buy,sell=quote.chunk(2,-1)
    denom=(buy+sell).clamp_min(1)
    return ((buy-sell)*100+denom//2)//denom


def decay(level):
    # One-month deviation loss. Smooth approximation to no-trade months,
    # fitted on the original native development panel only. Percentage units.
    magnitude=level.abs()
    delta=torch.where(level>0,55300+83*magnitude//10000+31*magnitude**2//(10**11),
                      8800+83*magnitude//10000+234*magnitude**2//(10**11))
    amount=(magnitude-delta).clamp_min(0)
    return torch.where(amount<3*S//10,0,level.sign()*amount)


def clear_volume(before,amounts,commissions,phase=0,truncate=False):
    """Conditional price diagnostic with a fixed, ex ante within-month timing."""
    if phase not in (0,15,30):
        raise ValueError('unsupported phase')
    start=before+(decay(before)-before)*phase//30
    bought,sold=amounts.chunk(2,-1)
    unit=amounts.new_tensor(ALL_LOTS[:before.size(-1)])*S
    if ((bought%unit!=0)|(sold%unit!=0)|(bought<0)|(sold<0)).any():
        raise ValueError('requires integral normal-size lots')
    # Ongoing bidirectional trades have unknown intramonth order. Never use
    # the target closing stock to decide which sign came first.
    debit,_,middle=order(start,bought//unit,commissions)
    credit,_,end=order(middle,-(sold//unit),commissions)
    if truncate:
        credit=credit//S*S
        debit=-((-debit)//S*S)
    return (debit+credit).sum(-1),end+(decay(end)-end)*(30-phase)//30
