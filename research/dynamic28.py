"""Twenty-year mobilization exercise. Policies never receive the random tape."""
from typing import NamedTuple
import numpy as np


class Tape(NamedTuple):
    menus: np.ndarray
    onset: np.ndarray
    duration: np.ndarray
    demand: np.ndarray


class View(NamedTuple):
    left: int
    alloy: np.ndarray
    research: np.ndarray
    forge: np.ndarray
    lab: np.ndarray
    reserve: np.ndarray
    target: np.ndarray
    learned: np.ndarray
    short: np.ndarray
    pending: np.ndarray
    war: np.ndarray
    age: np.ndarray
    cards: np.ndarray


class State(NamedTuple):
    alloy: np.ndarray
    research: np.ndarray
    forge: np.ndarray
    lab: np.ndarray
    reserve: np.ndarray
    target: np.ndarray
    learned: np.ndarray
    short: np.ndarray
    pending: np.ndarray


def prepare(fit,n,seed,hard=False):
    # Changed-menu frequencies, never probabilities for unobserved vanilla cards.
    rng=np.random.default_rng(seed)
    freq={int(k):v for k,v in fit['offers'].items()}
    if sum(freq.values())!=fit['changes'] or not all(0<=k<32 for k in freq):
        raise ValueError('Invalid card histogram')
    step=int(fit['gap'])
    if not 1<=step<=60:
        raise ValueError('Bad observation interval')
    times=tuple(range(0,240,step))
    menus=rng.choice(sorted(freq),size=(len(times),n),
                     p=[freq[k]/fit['changes'] for k in sorted(freq)])
    def draw(lo,hi):
        return rng.integers(lo,hi+1,n)
    # For stress testing we deliberately oversample wars relative to the lab.
    war=rng.random(n)<(.9 if hard else .55)
    onset=np.where(war,draw(22,110) if hard else draw(48,182),999)
    span=int(np.median(fit['war_span']))
    duration=draw(span+15,span+45) if hard else draw(max(1,span-12),span+12)
    demand=draw(-7,7)+round(fit['gross_use'])
    forge=draw(-9,6)+round(fit['alloy'])
    lab=draw(-40,40)+round(fit['science'])
    a=draw(100,1000)
    zero=np.zeros_like(a)
    reserve=a+240*forge+draw(300,3000)
    target=240*lab+draw(2400,8200)
    return State(a,zero,forge,lab,reserve,target,zero,zero,zero),Tape(menus,onset,duration,demand),times


def see(s,tape,i,t):
    active=(t>=tape.onset)&(t<tape.onset+tape.duration)
    return View(240-t,*s,np.where(active,tape.demand,0),np.where(active,t-tape.onset,0),
                tape.menus[i]&~s.learned)


# The five visible bits and the order family fully determine the first offer.
# Entries 0..31 prefer science, 32..63 prefer resources. Zero means wait.
_PICK_TABLE = np.array([
    next((bit for bit in priority if mask & bit), 0)
    for priority in ((2,1,16,4,8), (16,4,8,2,1))
    for mask in range(32)
], dtype=np.intp)
_PICK_TABLE.flags.writeable = False


def pick(view,orders):
    index = (view.cards & np.intp(31)) | np.where(orders >= 2, 32, 0)
    return _PICK_TABLE[index].astype(np.result_type(orders.dtype, np.intp), copy=False)


def advance(v,orders,months,tape):
    if orders.shape!=v.war.shape or orders.dtype.kind not in 'iu' or np.any((orders<0)|(orders>3)):
        raise ValueError('Invalid policy action')
    card=pick(v,orders)
    industry=orders%2
    # One funded workforce tranche commissioned per window, after a 12-month delay.
    # New research takes effect next window. Its payoffs are scenario assumptions.
    t=240-v.left
    if months < 1 or months > v.left:
        raise ValueError("Invalid settlement interval")
    if months < 12 or v.pending.any():
        # Each pair of bits records one cohort due in 1..12 months (lab=1, forge=2).
        # Apply employment at the boundary, after the last month of construction.
        queue=v.pending | ((industry.astype(np.int64)+1)<<22)
        a,r,short=v.alloy,v.research,v.short
        forge,lab=v.forge,v.lab
        for k in range(t,t+months):
            active=(tape.onset<=k)&(k<tape.onset+tape.duration)
            a=a+forge-active*tape.demand
            short=short+np.maximum(-a,0)
            a=np.maximum(a,0)
            r=r+lab
            forge=forge+3*((queue&3)==2)
            lab=lab+4*((queue&3)==1)
            queue=queue>>2
        forge=forge+2*(card==4)+(card==8)+4*(card==16)
        lab=lab+5*(card==1)+7*(card==2)
        return State(a,r,forge,lab,v.reserve,v.target,v.learned|card,short,queue)
    begin=np.clip(tape.onset-t,0,months)
    end=np.clip(tape.onset+tape.duration-t,0,months)
    def stock(m):
        return v.alloy+m*v.forge+3*industry*np.maximum(m-12,0)-tape.demand*np.maximum(np.minimum(m,end)-begin,0)
    # Minimum of the piecewise affine inventory is at an endpoint or a slope change.
    low=np.minimum.reduce([v.alloy,stock(end),stock(min(12,months)),stock(months)])
    short=np.maximum(0,-low)
    a=stock(months)+short
    r=v.research+months*v.lab+4*(1-industry)*max(0,months-12)
    forge=v.forge+industry*3+2*(card==4)+(card==8)+4*(card==16)
    lab=v.lab+4*(1-industry)+5*(card==1)+7*(card==2)
    return State(a,r,forge,lab,v.reserve,v.target,v.learned|card,v.short+short,v.pending)


def gaps(v):
    return v.reserve-v.alloy-v.left*v.forge, v.target-v.research-v.left*v.lab


def reactive(v):
    # A rolling version of the existing wartime / low-stock posture.
    return 3*((v.war>0)|(v.alloy<100)).astype(np.int64)


def balance(v):
    # Equalize uncovered workforce-months, using only observable war pressure.
    a,r=gaps(v)
    pressure=v.war*np.minimum(v.left,np.maximum(5,35-v.age))
    industry=((a+pressure)*4>r*3)|((v.war>v.forge)&(v.alloy<400))
    return 3*industry.astype(np.int64)


def forecast(v):
    # Prefer science offers until the projected science target is covered.
    a,r=gaps(v)
    need=a+v.war*np.minimum(v.left,np.maximum(5,35-v.age))
    return (4*need>3*r).astype(np.int64)+2*(r<=0)


def features(v):
    a,r=gaps(v)
    return np.stack([np.full(v.alloy.shape,v.left/240),v.alloy/5000,v.research/30000,v.forge/50,v.lab/150,
        v.reserve/10000,v.target/40000,v.war/50,v.age/60,a/3000,r/6000,
        (4*a-3*r)/10000,v.short/500,*[(v.cards>>i)&1 for i in range(5)],
        *[(v.learned>>i)&1 for i in range(5)]],1).astype(np.float32)


def score(s):
    return (s.short==0)&(s.alloy>=s.reserve)&(s.research>=s.target)


def value(s):
    loss=(np.maximum(0,s.reserve-s.alloy)/1500+np.maximum(0,s.target-s.research)/2000+
          s.short/400+(s.short>0)*1.)
    return score(s)*2.-np.minimum(loss,5.)


def play(case,policy,record=False):
    s,tape,times=case
    history=[]
    for i,t in enumerate(times):
        v=see(s,tape,i,t)
        act=policy(v)
        if record:
            history.append((v,act))
        s=advance(v,act,(times+(240,))[i+1]-t,tape)
    return s,history


def counterfactual(case,history,i,ids,*,utility=value):
    # Offline labels only. Intervene now, then apply the same balance rule.
    _,tape,times=case
    idx=np.repeat(ids,4)
    t=Tape(tape.menus[:,idx],tape.onset[idx],tape.duration[idx],tape.demand[idx])
    obs=history[i][0]
    v=View(obs.left,*(x[idx] for x in obs[1:]))
    for j in range(i,len(times)):
        if j!=i:
            v=see(s,t,j,times[j])
        action=np.tile(np.arange(4),len(ids)) if j==i else balance(v)
        s=advance(v,action,(times+(240,))[j+1]-times[j],t)
    return utility(s).reshape(-1,4)
