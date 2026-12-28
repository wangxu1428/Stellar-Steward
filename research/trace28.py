"""Replay exogenous lab signals in a synthetic economy. Never consume player saves."""
from pathlib import Path
import argparse
import json
import numpy as np
from . import dynamic28 as d
from .calibrate28 import mask


def observed(profile,history):
    from lab.invest25 import readings
    plan=json.loads((profile/'plan.json').read_text('utf8'))
    trace=readings((profile/'logs/game.log').read_text('utf8'),plan)
    months=json.loads(history.read_text('utf8'))['months']
    if len(months)!=241:
        raise ValueError('Expected twenty years')
    pulse={}
    for line in trace.splitlines():
        if 'SSTWAR19|' not in line:
            continue
        key,date,_,mode=line.split('SSTWAR19|')[1].strip().split('|')
        if (key,date) in pulse:
            raise ValueError('Repeated action')
        pulse[key,date]=mode
    profiles=[]
    for key,decision in plan['decisions'].items():
        cid=str(decision['country_id'])
        rows=[m['rows'][cid] for m in months]
        flags=np.array([pulse[key,m['date']]=='war' for m in months[:-1]])
        if not flags.any():
            continue
        start=int(flags.argmax())
        if not flags[start:start+flags.sum()].all():
            raise ValueError('This experiment assumes one contiguous observed war')
        counts=np.array([mask(r['investment']['cards']) for r in rows[:-1]])
        stock=np.array([r['stock']['alloys'] for r in rows])
        net=np.array([r['net']['alloys'] for r in rows[:-1]])
        residual=stock[:-1]+net-stock[1:]
        profiles.append(dict(start=start,length=int(flags.sum()),cards=counts,
            pressure=np.maximum(0,residual)*flags,initial=(stock[:-1]+net)[flags],actual=stock[1:][flags]))
    return profiles


def history_keys(residual,threshold):
    bits=residual>threshold
    return ['' if i<2 else str(int(bits[i-2]))+str(int(bits[i-1])) for i in range(len(bits))]


def learn_pressure(training,threshold):
    # Two completed months only. Keep the fallback for unseen contexts.
    groups={}
    for p in training:
        gap=p['initial']-p['actual']
        for key,amount in zip(history_keys(gap,threshold),gap):
            if key:
                groups.setdefault(key,[]).append(amount)
    return {k:max(0.,float(np.median(v))) for k,v in groups.items()}


def errors(profiles,fit,lookup):
    x,y=[np.concatenate([p[k] for p in profiles]) for k in ('initial','actual')]
    out={}
    adaptive=np.array([lookup.get(k,0) for p in profiles for k in
        history_keys(p['initial']-p['actual'],fit['gross_use'])])
    for name,rate in [('net',0),('previous',12),('fitted',fit['gross_use']),('lagged',adaptive)]:
        e=np.maximum(x-rate,0)-y
        out[name]=dict(n=len(e),mae=float(np.abs(e).mean()),bias=float(e.mean()),
                       rmse=float(np.sqrt(np.mean(e**2))))
    return out


def numpy_policy(path,group=None):
    from safetensors.numpy import load_file
    if group is None:
        files=[path/f'policy-{k}.safetensors' for k in (28001,28201,28401)]
    else:
        if type(group) is not int or not 0<=group<4:
            raise ValueError('Expected experiment group 0 to 3')
        files=[path/'selected'/f'g{group}-{k}.safetensors' for k in range((3,3,3,1)[group])]
    models=[load_file(str(f)) for f in files]
    def policy(v):
        prob=[]
        for m in models:
            x=d.features(v)
            for i in ('0','2','4'):
                x=x@m[i+'.weight'].T+m[i+'.bias']
                if i!='4':
                    x=x/(1+np.exp(-x))
            p=np.exp(x-x.max(1,keepdims=True))
            prob.append(p/p.sum(1,keepdims=True))
        return np.mean(prob,axis=0).argmax(1)
    return policy


forecast=d.forecast


def replay(s,tape,times,policy,debits):
    # Show only the fitted rate in wartime. Realized spending is read AFTER commitment.
    for i,t in enumerate(times):
        v=d.see(s,tape,i,t)
        order=policy(v)
        width=(times+(240,))[i+1]-t
        nxt=d.advance(v,order,width,tape)
        a,short=s.alloy,s.short
        for j in range(width):
            a=a+s.forge+3*(order%2)*(j>=12)-debits[t+j]
            short=short+np.maximum(0,-a)
            a=np.maximum(a,0)
        s=nxt._replace(alloy=a,short=short)
    return s


def examine(profiles,fit,model,n=4096):
    reports=[]
    for j,row in enumerate(profiles):
        s,_,times=d.prepare(fit,n,905011+j)
        tape=d.Tape(np.broadcast_to(row['cards'][list(times),None],(len(times),n)),
            np.full(n,row['start']),np.full(n,row['length']),np.full(n,round(fit['gross_use'])))
        result=dict(n=n,start=row['start'],months=row['length'])
        for name,act in [('balance',d.balance),('forecast',forecast),('ensemble',model)]:
            after=replay(s,tape,times,act,row['pressure'])
            result[name]=dict(wins=int(d.score(after).sum()),short=int((after.short>0).sum()))
        reports.append(result)
    return reports


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('paths',nargs=6,type=Path)
    u,v,p,h,calibration,weights=cli.parse_args().paths
    if u.resolve()==p.resolve() or v.resolve()==h.resolve():
        cli.error('Separate fitting and replay arms required')
    profiles=observed(p,h)
    fit=json.loads(calibration.read_text())['fit']
    lookup=learn_pressure(observed(u,v),fit['gross_use'])
    print(json.dumps(dict(pressure=lookup,errors=errors(profiles,fit,lookup),
                          replay=examine(profiles,fit,numpy_policy(weights)))))
