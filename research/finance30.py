"""Finite-horizon monthly policy search. Prices are fixed executable-quote scenarios.

One inventory unit is one month's shortfall. Emergency diversion covers one unit
at a strategic opportunity cost. An uncovered unit incurs at least replacement
ask, separately from stage and default costs. No monetary reward for going short.
"""
import numpy as np

ACTIONS=('hold','buy_one','buy_three','sell_one','sell_spare','divert')
WIDTH=9
# Status -2 inactive, -1 awaiting confirmation, 0 active tail, 1..99 active, 100 default.
STATES=103*WIDTH


def structure():
    idx=np.arange(STATES)
    p=idx//WIDTH-2
    s=idx%WIDTH
    a=np.arange(len(ACTIONS))[None,:]
    bank=s[:,None]
    qty=np.select([a==1,a==2,a==3,a==4],[1,3,-1,-bank],0)
    pay=bank+qty
    divert=(a==5)
    end=np.maximum(0,pay-1+divert)
    lost=(pay==0)&~divert
    # A balance of 4 income / 5 costs has monthly deficit progress +2.
    step=np.where(divert,-5,np.where(end>0,-1,2))
    stage=p[:,None]
    nxt=np.select([stage==100,stage==-2,stage==-1,stage==0],
        [100,np.where(end==0,-1,-2),np.where(end==0,15,-2),-2],
        np.clip(stage+step,0,100))
    nxt=np.where((stage<0)&divert,-2,nxt)
    legal=(pay>=0)&(pay<WIDTH)&~((a==4)&(bank==0))
    # Gather runs before the action mask. An illegal order must have a safe index.
    indices=np.where(legal,(nxt+2)*WIDTH+end,idx[:,None])
    return p,s,qty,divert,lost,legal,indices.astype(np.int64)


def solve(cases,horizon=24,device='cpu',*,no_entry=False):
    import torch
    if not 1<=horizon<=120:
        raise ValueError('Invalid horizon')
    def tensor(x):
        return torch.as_tensor(x,device=device)
    p,s,qty,divert,lost,legal,nxt=map(tensor,structure())
    if no_entry:
        # The constrained optimizer may sell and divert but must keep the
        # economy out of a shortfall and pay every unit due.
        legal=legal & ((p!=-2)[:,None] | (~lost & ((nxt//WIDTH-2)==-2)))
    cfg=tensor(np.asarray(cases,dtype=np.float32))
    if cfg.ndim!=2 or cfg.shape[1]!=9 or not torch.isfinite(cfg).all():
        raise ValueError('Expected ask, bid, diversion, disruption, default and four stage values')
    ask,bid,alt,pain,default=[x[:,None,None] for x in cfg[:,:5].T]
    if (cfg[:,:5]<0).any() or (ask<bid).any() or (ask==0).any():
        raise ValueError('Invalid costs')
    cash=torch.where(qty>0,-qty*ask,-qty*bid)-divert*alt-lost*(ask+pain)
    effect=cfg[:,5:][:,(p.clamp(0,99)//25)]*((p>=0)&(p<100))
    # Default terminates the episode. Value recovery as enough diversions to exit,
    # including the observed modifier tail, without counting future benefits.
    terminal=s*bid[:,:,0]-torch.where(p>=0,(p.clamp(0,99)+4)//5+1,0)*alt[:,:,0]
    terminal=torch.where(p==100,-default[:,:,0],terminal)
    v=terminal
    records=[]
    for _ in range(horizon):
        q=cash+effect[:,:,None]+v[:,nxt]
        q=torch.where(legal,q,-torch.inf)
        q=torch.where((p==100)[None,:,None],-default,q)
        v,action=q.max(2)
        records.append(action.to(torch.uint8))
    return v.cpu().numpy(),torch.stack(records[::-1]).cpu().numpy()


def rollout(case,actions,stock=4,progress=-2):
    if not 0<=stock<WIDTH or not -2<=progress<=99:
        raise ValueError('Invalid starting state')
    ask,bid,alt,pain,default,*effects=case
    cash=0.
    history=[]
    status=progress
    for row in actions:
        action=int(row[(status+2)*WIDTH+stock])
        if not 0<=action<len(ACTIONS):
            raise ValueError('Invalid action')
        qty=(0,1,3,-1,-stock,0)[action]
        before=status
        stock+=qty
        if not 0<=stock<WIDTH:
            raise ValueError('Infeasible order')
        switch=action==5
        missed=stock==0 and not switch
        cash-=qty*(ask if qty>0 else bid)+switch*alt+missed*(ask+pain)
        stock=max(stock-1+switch,0)
        if status>=0:
            cash+=effects[status//25]
            status=-2 if status==0 else max(0,min(100,status+(-5 if switch else -1 if stock else 2)))
        elif stock or switch:
            status=-2
        else:
            status=-1 if status==-2 else 15
        history.append([ACTIONS[action],int(stock),int(before),int(status),int(missed)])
        if status==100:
            return cash-default,history
    return cash+stock*bid-(0 if status<0 else ((status+4)//5+1)*alt),history


def confidence_check(cases,v,policy):
    for i,row in enumerate(cases):
        for stock,status in [(4,-2),(2,15),(1,24),(6,67),(0,99)]:
            actual,_=rollout(row,policy[:,i],stock,status)
            if not np.isclose(v[i,(status+2)*WIDTH+stock],actual,rtol=1e-5,atol=.001):
                raise ArithmeticError('Bellman and independent execution disagree')
