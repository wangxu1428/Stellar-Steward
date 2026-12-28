"""Single-account clearing of limited trades at an endogenous bid/ask spread."""
import torch
from .production56 import S


def quotes(book):
    # Prices in basis points of 100 trade per lot. Explicit spread and a
    # bounded book, not an estimate of an unknown future transaction price.
    return book*1300,book*700


def clear(b,s,stock,freeze):
    lots=s.lots
    ask,bid=quotes(s.book)
    free=stock[:,:5]
    valid=b.valid[:,:5]
    expected=free+3*s.net[:,:5]
    # Shortage prevention takes precedence. Mineral and ship orders compete
    # for the same settlement currency. A missing account can never be traded.
    target=s.reserve.expand_as(free).clone()
    target[:,1]+=s.site_need
    target[:,4]+=s.ship_need
    deficit=(target-expected)*1000//lots
    shortage=expected<0
    value=deficit.clamp(-10000,10000)+shortage*100000
    ok=(deficit>0)&valid&((s.book<17500)|shortage)&(free+lots<=b.limit[:,:5])
    rank=value.masked_fill(~ok,-999999)
    priority=rank.argmax(1)
    want=ok&(s.goods==priority[:,None])
    order=(ask*want).sum(1)
    guard=((-s.net[:,6]).clamp_min(0)+50*S)
    need=(order>0)&(stock[:,6]<order+guard)
    # One sale OR one purchase. Allow scarce trade to be replenished from
    # realized surpluses. Never sell against forecast income alone.
    excess=(free-target-lots*4)//lots
    can_sell=(excess>0)&valid&(s.net[:,:5]>0)&(s.book>5500)&~want
    sale=(s.goods==excess.masked_fill(~can_sell,-1).argmax(1,keepdim=True))&can_sell
    active=~freeze.market
    sell=sale&((need|(stock[:,6]<guard))&active)[:,None]
    buy=want&((~need)&active)[:,None]
    volume=(buy.long()-sell.long())*lots
    trade=(bid*sell-ask*buy).sum(1)
    delta=torch.zeros_like(stock)
    delta[:,:5]=volume
    delta[:,6]=trade
    update=(s.book+(buy.long()-sell.long())*240+
            (10000-s.book).clamp(-85,85)).clamp(2500,40000)
    s.book=torch.where(active[:,None],update,s.book)
    return delta


def settle(stock,bill):
    # A lane cannot be partially financed, nor may the production earned later
    # in the same month cover a commitment at the start of the month.
    accept=((bill>=0)&(bill<=stock)).all(1)
    paid=bill*accept[:,None]
    return stock-paid,accept,paid
