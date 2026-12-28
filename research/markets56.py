"""Single-account clearing of limited trades at an endogenous bid/ask spread."""
import torch
from .production56 import S
from .quotes56 import order,decay


def quotes(book):
    # Prices in basis points of 100 trade per lot. Explicit spread and a
    # bounded book, not an estimate of an unknown future transaction price.
    return book*1300,book*700


def clear(b,s,stock,freeze):
    """Decide a sale and a purchase from the current state and empty lanes."""
    free=stock[:,:5]
    need=s.reserve.expand_as(free).clone()
    need[:,1]+=s.site_need
    need[:,2:4]+=s.colony_need
    need[:,4]+=s.ship_need
    level=(s.book-10000)*1000
    at=level+(decay(level)-level)//2
    pressure=free+3*s.net[:,:5]
    emergency=pressure<0
    shortage=(need-pressure)*1000//s.lots
    valid=b.valid[:,:5]&(~freeze.market)[:,None]
    # A normal-size lot must fit before the next month. No storage credit
    # is assumed from projects or from later maintenance.
    room=(b.limit[:,:5]-free).clamp_min(0)//s.lots
    how_many=((shortage+999)//1000).clamp(0,10).minimum(room)
    eligible=(how_many>0)&valid&((s.book<=17500)|(emergency))&((s.cooldown>=0)|emergency)
    # Optional procurement. Thresholds are scenario assumptions, not values
    # supplied by a future order log. Never displace an impending shortage.
    strategic=((s.goods==1)&(free<800*S))|((s.goods==4)&(free<400*S))
    bulk=(stock[:,6]>=2000*S)[:,None]&strategic&valid&(s.book<=16000)&(s.cooldown>=0)&(room>=10)
    eligible|=bulk
    how_many=torch.where(bulk,10,how_many)
    shortage+=bulk*500
    urgency=(shortage+100000*emergency).masked_fill(~eligible,-10**9)
    wanted=(s.goods==urgency.argmax(1,keepdim=True))&eligible
    units=how_many*wanted
    reserve=50*S+(-s.net[:,6]).clamp_min(0)
    cash=stock[:,6]-reserve
    # The emergency order targets the same three-month shortfall as selection.
    # Selling at most one commodity each month can require several rounds.
    rescue,_,_=order(at,units,b.fee,s.lots)
    cash_short=(cash+rescue.sum(1)<0)&(emergency&wanted).any(1)
    # Sell near capacity or when an emergency order is unaffordable.
    ratios=free*1000//b.limit[:,:5].clamp_min(1)
    excess=(free-need-4*s.lots)//s.lots
    seller=valid&~wanted&(s.net[:,:5]>0)&(s.cooldown<=0)&(s.book>=2400)&(excess>0)
    full=ratios>=900
    seller&=full|cash_short[:,None]
    priority=ratios.masked_fill(~seller,-1)
    sale=(s.goods==priority.argmax(1,keepdim=True))&seller
    magnitude=excess.clamp_min(0).minimum(torch.where(full,50,10))
    sell=-sale.long()*magnitude
    credit,volume,post=order(at,sell,b.fee,s.lots)
    credit=credit//S*S
    fits=(credit.sum(1)+stock[:,6]<=b.limit[:,6])[:,None]
    sell=sell*fits
    volume=volume*fits
    post=torch.where(fits,post,at)
    received=(credit*fits).sum(1)
    # All ten candidate basket sizes are priced independently with depth.
    candidate=s.candidates*wanted[:,None,:]
    amount,_,_=order(post[:,None,:],candidate,b.fee[:,None,:],s.lots)
    ok=(amount.sum(2)+cash[:,None]+received[:,None])>=0
    possible=(candidate<=units[:,None,:])&ok[:,:,None]
    buy=(candidate*possible).amax(1)
    debit,delivery,end=order(post,buy,b.fee,s.lots)
    change=torch.zeros_like(stock)
    change[:,:5]=volume+delivery
    change[:,6]=received+debit.sum(1)
    aged=end+(decay(end)-end)//2
    next_book=10000+torch.div(aged,1000,rounding_mode='trunc')
    s.book=torch.where(freeze.market[:,None],s.book,next_book)
    remaining=(s.cooldown.abs()-1).clamp_min(0)*s.cooldown.sign()
    s.cooldown=torch.where(buy>0,3,torch.where(sell<0,-3,remaining))
    return change


def settle(stock,bill):
    # A lane cannot be partially financed, nor may the production earned later
    # in the same month cover a commitment at the start of the month.
    accept=((bill>=0)&(bill<=stock)).all(1)
    paid=bill*accept[:,None]
    return stock-paid,accept,paid
