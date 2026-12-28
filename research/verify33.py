"""Independent validation of simulated paired rollouts and L2 eligibility."""
import json
import math
from pathlib import Path
import numpy as np
from . import tools32 as e

sim=e.sim
ARMS=['frozen','sft','dpo','orpo','soft','hard','mixed']
RULES=['reactive','forecast','balance']


def comparison(x,y,multiplicity=42):
    x,y=np.asarray(x,dtype=bool),np.asarray(y,dtype=bool)
    if x.ndim!=1 or x.shape!=y.shape or len(x)!=144:
        raise ValueError('Three matched 48-episode blocks required')
    gain=int((x&~y).sum())
    loss=int((~x&y).sum())
    diff=(x.astype(int)-y.astype(int)).reshape(3,48).sum(1)
    n=gain+loss
    # Prespecified one-sided exact paired sign test. Family includes six
    # alternatives and the frozen baseline against three rules in two domains.
    tail=sum(math.comb(n,k) for k in range(gain,n+1))/2**n
    adjusted=min(1.,tail*multiplicity)
    return dict(gain=gain,loss=loss,difference=diff.tolist(),adjusted_p=adjusted,
                passes=bool(adjusted<.05 and np.all(diff>0)))


def verify(root,fit,repair=False):
    root=Path(root)
    prefix='repair' if repair else 'audit'
    results=json.loads((root/('repair.json' if repair else 'complete.json')).read_bytes())
    arms=['frozen','small','one','anchored','balanced'] if repair else ARMS
    start=338400 if repair else 335000
    checks={}
    for hard,domain in enumerate(('fit','test')):
        report=results['tests'][domain]
        seeds=[start+100*hard+k for k in range(3)]
        if seeds!=report['seeds']:
            raise ValueError('Wrong holdout')
        with np.load(root/(prefix+'-'+domain+'.npz'),allow_pickle=False) as data:
            scores={}
            for name in RULES+arms:
                passed=[]
                for j,seed in enumerate(seeds):
                    case=sim.prepare(fit[domain],48,seed,bool(hard))
                    if name in RULES:
                        outcome=sim.play(case,getattr(sim,name))[0]
                    else:
                        seq=data['paths'][:,arms.index(name),48*j:48*j+48]
                        outcome=e.replay(case,seq)
                    passed.append(sim.score(outcome))
                combined=np.concatenate(passed)
                np.testing.assert_array_equal(data[name],combined)
                np.testing.assert_array_equal(report['passed'][name],np.sum(passed,axis=1))
                scores[name]=combined
            union=np.logical_or.reduce([scores[x] for x in RULES])
            checks[domain]=dict(wins={k:int(v.sum()) for k,v in scores.items()},
                unique={a:int((scores[a]&~union).sum()) for a in arms},
                comparisons={a:{b:comparison(scores[a],scores[b],72) for b in RULES} for a in arms})
    selected=[a for a in arms if all(c['comparisons'][a][b]['passes'] for c in checks.values() for b in RULES)]
    return dict(domains=checks,stable_in_sim=selected,release=False,
                reason='Native gameplay, expert replay and crisis evidence still required')


def recovery(root,fit):
    with np.load(Path(root)/'failures.npz',allow_pickle=False) as data:
        n=0
        for k in range(2):
            case=sim.prepare(fit['fit'],64,331101+k,bool(k))
            region=slice(64*k,64*(k+1))
            seq=data['actions'][:,region]
            base=e.replay(case,seq)
            success=sim.score(base)
            np.testing.assert_array_equal(success,data['success'][region])
            recover=np.zeros(64,bool)
            for i in range(len(seq)):
                alt=seq.copy()
                alt[i]^=1
                test=e.replay(case,alt)
                np.testing.assert_allclose((sim.value(test)-sim.value(base))*~success,
                                           data['delta'][i,region],atol=1e-9,rtol=0)
                recover|=sim.score(test)&~success
            n+=int(recover.sum())
    return n
