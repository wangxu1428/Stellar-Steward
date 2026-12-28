"""Experimental purchasing policy for simulated distress windows. No live orders.

A monthly observation supplies exogenous net flows and quotes. Initial cash,
goods, a recurring extra expense, a known invoice and caps are synthetic.
Only the current month's flows enter the decision, never the next observation.
No reconstruction of player actions, native price response or combat rewards.
"""
import argparse
import json
from pathlib import Path
import numpy as np

H=12
ACTIONS=('wait','just_in_time','spread','frontload')
# remaining time, need above cap, spendable cap, stock cover, projected margin, trade flow
SHAPE=(H,4,4,4,5,3)
SIZE=int(np.prod(SHAPE))


def series(profile,*,start=0,months=600):
    from lab import audit,observer
    info=audit.audit(profile,fixtures=False)
    if (info['kind']!='game' or info['template']!='contingency' or info['build']!='4.6.2'
            or info['script_alerts'] or info['late_buffered']):
        raise ValueError('need an audited 4.6.2 crisis run')
    frames=observer.parse_log((profile/'logs/game.log').read_text('utf8',errors='replace'),info['run_id'])
    if start<0 or months<H or len(frames)<start+months+1 or any(
            v['days_passed']!=30*i for i,v in enumerate(frames[:start+months+1])):
        raise ValueError('need contiguous pre-crisis coverage')
    data=[]
    for v in frames[start:start+months]:
        res=v['resources']
        price=v['prices']['consumer_goods']['buy']
        data.append([int(np.floor(res['consumer_goods']['net'])),int(np.floor(res['trade']['net'])),
                     int(np.ceil(100*price)) if price else 0])
    return np.array(data,dtype=np.int64),info


def sample(rng,data,n):
    # A stress test, not replay of the original player's stocks or expenses.
    if data.ndim!=2 or data.shape[1]!=3 or len(data)<H or np.any(data[:,2]<0):
        raise ValueError('bad market path')
    starts=rng.integers(0,len(data)-H+1,n)
    path=data[starts[:,None]+np.arange(H)]
    income=path[:,:,0]-rng.integers(0,21,(n,1))
    trade=path[:,:,1]*100
    return (income,trade,path[:,:,2],rng.integers(1,61,n),
            100*rng.integers(15,271,n),rng.integers(20,141,n),
            rng.choice([10,15,20,25,30],n))


def options(stock,cash,net,flow,quote,bill,cap,left):
    # Preserve at least one unit of trade even on a negative cashflow.
    budget=np.maximum(0,cash+np.minimum(flow,0)-100)
    possible=np.where(quote>0,np.minimum(cap,budget//np.maximum(quote,1)),0)
    need=np.maximum(0,1-stock-net+(bill if left==1 else 0))
    total=bill+1-stock-net*left
    smooth=np.maximum(need,(total+left-1)//left)
    qty=np.minimum(np.stack([np.zeros_like(need),need,smooth,possible],axis=1),possible[:,None])
    # Remove duplicate quantities. JIT and spread still resolve to equivalent legal amounts.
    legal=np.concatenate([np.ones((len(qty),1),dtype=bool),np.diff(qty,axis=1)>0],axis=1)
    # Reject a preventable shortfall now. If no legal purchase can cover
    # this settlement, do not spend the remaining trade for no survival gain.
    safe=np.where((need<=possible)[:,None],qty>=need[:,None],qty==0)
    legal &= safe
    key=np.ravel_multi_index((np.full_like(net,left-1),np.digitize(need,[1,6,16]),
        np.digitize(possible*100//cap,[1,50,100]),np.digitize(stock,[6,21,51]),
        np.digitize(total*100//(cap*left),[1,35,75,101]),
        np.digitize(flow*100//np.maximum(1,cap*quote),[50,100])),SHAPE)
    return key,qty,legal


def run(data,table,mode='learned',*,rng=None,epsilon=0.0,intervene=None):
    net,flow,price,stock,cash,bill,cap=data
    n=len(bill)
    ids=np.arange(n)
    alive=np.ones(n,dtype=bool)
    cost=np.zeros(n,dtype=np.int64)
    history=[]
    survived=np.zeros(n,dtype=np.int64)
    for i in range(H):
        left=H-i
        k,qty,legal=options(stock,cash,net[:,i],flow[:,i],price[:,i],bill,cap,left)
        if mode=='learned' and isinstance(table,dict):
            pick=np.argmax(legal & (qty==qty[:,2:3]),axis=1)
            recommended=table['policy'][k]
            pick=np.where((recommended>=0) & legal[ids,recommended],recommended,pick)
        elif mode=='learned':
            # Unseen rows fall back to spread, never to a future label.
            q=table[k]
            pick=np.argmax(np.where(legal,q,-np.inf),axis=1)
            unseen=(q==0).all(axis=1)
            pick=np.where(unseen,np.argmax(legal & (qty==qty[:,2:3]),axis=1),pick)
            if epsilon:
                explore=np.argmax(np.where(legal,rng.random(legal.shape),-1),axis=1)
                pick=np.where(rng.random(n)<epsilon,explore,pick)
            if not legal[ids,pick].all():
                raise ArithmeticError('unsafe action')
        else:
            pick=np.full(n,ACTIONS.index(mode))
        if intervene is not None:
            when,candidate=intervene
            if i==0:
                observed=np.full(n,-1)
            apply=(when==i) & alive & legal[ids,candidate] & (qty[ids,candidate]!=qty[ids,pick])
            observed[apply]=k[apply]
            pick=np.where(apply,candidate,pick)
        bought=np.where(alive,qty[ids,pick],0)
        debit=bought*price[:,i]
        if np.any(debit>np.maximum(0,cash-100)) or np.any(bought>cap):
            raise ArithmeticError('order not prefunded')
        cost+=debit
        stock=stock+bought+net[:,i]-(bill if left==1 else 0)
        cash=cash-debit+flow[:,i]
        valid=alive & (stock>=1) & (cash>=100)
        survived+=valid
        # Bankruptcy is absorbing. A final invoice must really be covered.
        reward=(valid.astype(float) if left==1 else 0.)-debit/500000.
        if epsilon: history.append((k,pick,alive,valid,reward))
        alive=valid
    if epsilon:
        # On-policy first-visit Monte Carlo control. Time is in the state.
        g=np.zeros(n)
        for key,act,before,after,r in reversed(history):
            g=r+after*g
            idx=(key*4+act)[before]
            if len(idx)==0:continue
            hits=np.bincount(idx)
            use=np.flatnonzero(hits)
            means=np.bincount(idx,weights=g[before])[use]/hits[use]
            flat=table.reshape(-1)
            flat[use]+=.22*(means-flat[use])
    result=dict(success=alive,spent=cost/100,months=survived)
    if intervene is not None:
        result['at']=observed
    return result


def improve(data,seed=462,iterations=96,batch=4096):
    """Paired Monte Carlo policy improvement over spreading the invoice.

    Compare one feasible deviation against the same trajectory, with identical
    future shocks, then revert to the baseline. Only observed state bins reach
    the policy. Sampling margins are regularization, not confidence intervals.
    """
    rng=np.random.default_rng(seed)
    stats=np.zeros((4,SIZE,4))
    for _ in range(iterations):
        paths=sample(rng,data,batch)
        base=run(paths,None,'spread')
        when=rng.integers(H,size=batch)
        for a in (0,1,3):
            alt=run(paths,None,'spread',intervene=(when,a))
            diff=alt['success'].astype(float)-base['success']
            advantage=diff-(alt['spent']-base['spent'])/5000
            use=alt['at']>=0
            for j,values in enumerate((np.ones(batch),diff,advantage,advantage**2)):
                stats[j,:,a]+=np.bincount(alt['at'][use],weights=values[use],minlength=SIZE)
    hits,wins,rewards,squares=stats
    n=np.maximum(1,hits)
    mean=rewards/n
    margin=2*np.sqrt(np.maximum(0,squares/n-mean**2)/n)
    conservative=np.where((hits>=32)&(wins>=0),mean-margin,0.)
    policy=np.where(conservative.max(1)>1e-9,conservative.argmax(1),-1)
    return dict(policy=policy,stats=stats)


def train(data,seed=462,iterations=96,batch=4096):
    rng=np.random.default_rng(seed)
    q=np.zeros((SIZE,4))
    for i in range(iterations):
        run(sample(rng,data,batch),q,rng=rng,epsilon=.4-.34*i/iterations)
    return q


def compare(data,q,seed=250462,n=32768):
    paths=sample(np.random.default_rng(seed),data,n)
    metrics={}
    outcomes={mode:run(paths,q,mode) for mode in (*ACTIONS,'learned')}
    for mode,y in outcomes.items():
        good=y['success']
        metrics[mode]=dict(successes=int(good.sum()),rate=round(float(good.mean()),6),
                      mean_trade_spent=round(float(y['spent'].mean()),3),
                      both_successes=int((good&outcomes['learned']['success']).sum()),
                      learned_only=int((~good&outcomes['learned']['success']).sum()),
                      baseline_only=int((good&~outcomes['learned']['success']).sum()))
        shared=good&outcomes['learned']['success']
        if shared.any():
            metrics[mode]['shared_extra_trade_for_learned']=round(float(
                (outcomes['learned']['spent']-y['spent'])[shared].mean()),3)
    return metrics


def experiment(training,testing,out,*,paired=False):
    x,first=series(training)
    y,other=series(testing)
    if first['log_hash']==other['log_hash']:
        raise ValueError('cannot evaluate on identical log')
    q=improve(x) if paired else train(x)
    metrics=compare(y,q)
    summary=dict(model='paired Monte Carlo improvement' if paired else 'on-policy tabular Monte Carlo control',
        source='synthetic decisions with observed flows',
        training_cases=96*4096,evaluation_cases=32768,training_seed=462,evaluation_seed=250462,
        training_controller=first['controller'],evaluation_controller=other['controller'],
        shared_opening=first['baseline']==other['baseline'],human_actions_observed=False,
        states=SIZE,actions=ACTIONS,metrics=metrics,
        live_orders=False,clears_verified=0)
    if paired:
        summary['changes_from_spread']=int((q['policy']>=0).sum())
        summary['late_windows']={}
        for name,path,seed in [('evaluation',testing,260462),('training',training,270462)]:
            z,_=series(path,start=600,months=120)
            summary['late_windows'][name]=dict(seed=seed,metrics=compare(z,q,seed=seed))
        summary['spread_regression']=any(m['learned']['successes']<m['spread']['successes']
            for m in [metrics]+[w['metrics'] for w in summary['late_windows'].values()])
    else:
        summary['nonzero_states']=int((q!=0).any(1).sum())
    out.mkdir(parents=True,exist_ok=False)
    if paired:
        np.savez(out/'policy.npz',**q)
    else:
        np.save(out/'policy.npy',q,allow_pickle=False)
    (out/'result.json').write_text(json.dumps(summary,indent=2,allow_nan=False),'utf8')
    return summary


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--paired',action='store_true')
    for k in ('training','testing','out'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    print(json.dumps(experiment(a.training,a.testing,a.out,paired=a.paired)))
