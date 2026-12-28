"""Structured tool protocol over dynamic28. The caller never sees the random tape."""
import numpy as np
if __package__:
    from . import dynamic28 as sim
else:
    import dynamic28 as sim

BITS=np.array([0,1,2,4,8,16])
TOKENS='ABCDEFGHIJKL'
PREFIX=('Meet both goals in 240 months. One tool letter. Lab/forge pairs: AB no tech, '
        'CD lab5, EF lab7, GH forge2, IJ forge1, KL forge4. Jobs activate after 12 months. '
        'Months,alloys,forge,science rate,war,war age,alloy gap,science gap,shortfall,offers: ')
WIDTHS=(3,5,3,3,3,3,6,6,5,5)


def observe(v):
    a,b=sim.gaps(v)
    # Zeros on the left produce equal token lengths for the pinned tokenizer.
    data=np.stack((np.full_like(a,v.left),v.alloy,v.forge,v.lab,v.war,v.age,a,b,v.short),1)
    return [' '.join(f'{int(x):+0{w+1}d}' for x,w in zip(row,WIDTHS))+' '+
            ''.join(str((int(c)>>i)&1) for i in range(5))+' ->'
            for row,c in zip(data,v.cards)]


def mask(view):
    available=(view.cards[:,None]&BITS[None,:])!=0
    available[:,0]=view.cards==0
    return np.repeat(available,2,axis=1)


def dispatch(view,act,months,tape):
    a=np.asarray(act)
    if (a.shape!=view.alloy.shape or a.dtype.kind not in 'iu' or
            np.any((a<0)|(a>=12)) or not mask(view)[np.arange(len(a)),a].all()):
        raise ValueError('Unavailable job/technology tool')
    # Pass the selected offer to the original picking and settlement operators.
    return sim.advance(view._replace(cards=BITS[a//2]),a%2,months,tape)


def repeat(case,g):
    s,t,ts=case
    return (sim.State(*(np.repeat(x,g) for x in s)),
            sim.Tape(np.repeat(t.menus,g,axis=1),*(np.repeat(x,g) for x in t[1:])),ts)


def grade(case):
    return {name:sim.play(case,fn)[0] for name,fn in
            (('balance',sim.balance),('reactive',sim.reactive),('forecast',sim.forecast))}


def record(s):
    return dict(n=len(s.alloy),success=int(sim.score(s).sum()),utility=float(sim.value(s).mean()),
                short=int((s.short>0).sum()),alloys=int((s.alloy>=s.reserve).sum()),
                science=int((s.research>=s.target).sum()))


def replay(case,history):
    s,t,ts=case
    if len(history)!=len(ts):
        raise ValueError('Incomplete decision sequence')
    for i,tm in enumerate(ts):
        v=sim.see(s,t,i,tm)
        s=dispatch(v,history[i],(ts+(240,))[i+1]-tm,t)
    return s


def ablate(case,history,won):
    # Flip only the workforce tool at two windows. Tech legality is unchanged.
    # A pair is essential when both one-change controls and the joint change fail.
    s0=replay(case,history)
    if not np.array_equal(sim.score(s0),won):
        raise ArithmeticError('Policy replay mismatch')
    singles=[]
    for i in range(len(history)):
        seq=history.copy()
        seq[i]^=1
        singles.append(sim.score(replay(case,seq)))
    witnessed=np.zeros(len(won),bool)
    examples=[]
    for i,a in enumerate(singles):
        for j,b in enumerate(singles[:i]):
            ids=won&~a&~b&~witnessed
            if not ids.any():
                continue
            seq=history.copy()
            seq[[j,i]]^=1
            joint=sim.score(replay(case,seq))
            ids&=~joint
            witnessed|=ids
            for k in np.flatnonzero(ids)[:2]:
                examples.append(dict(row=int(k),windows=[j,i],actions=''.join(TOKENS[x] for x in history[:,k])))
    return witnessed,examples
