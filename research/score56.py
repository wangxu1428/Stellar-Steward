"""Holdout scoring. Called after the blind projection has been materialized."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import lzma
import numpy as np
import torch
from .industrial56 import split,digest,start,timed
from .production56 import S,BASKET,inputs,close
from .planning56 import SCENARIOS,BILLS,tradition_cost
from .joint54 import load

SECTORS='43e594cc5824724d874e4574ed09b8ee3068737bdc96b4ebcb946f4bdfe25b2b'
CONTRACTS='35c355c8b8622ca1400bba371b3494b3d17e577bde7aba0ffcb405af61efb833'
FURTHER={'ga25dr':'05f443bd8101b9a92f5a18d5550288d90c13c5081a850470af811ab05baaa2ca',
         'ga25dg':'6f499cb6356ff279641bb880e32354eeff4f19a2f2fc1ff8cf1cfd6e7e7fef55'}
LABELS={'external':'8e3a14e19df75a6b258f6de9e66422fb9b07c0fe84a06003f32c76a8310e55b6',
        'second':'ee9ec7968d02555f17eba488a08cea175948fe56ecf7f062b3a2b01f2b2eb992',
        'later':'a626981900ddda4eb9a9517269a3f4ee80cc07f0638dcc27a4d327e709ec68a5',
        'last':'7d24e90d4397172782904a31b5fb4c8d1dd04babb8662757aa291839d0f955c7'}


def unpack(path,name,shape,expected):
    arms,n,k,features=shape
    raw=lzma.decompress((path/(name+'.xz')).read_bytes())
    d=np.frombuffer(raw,dtype='<i8').reshape(features,arms,k,n)
    a=d.transpose(1,3,2,0).cumsum(1)
    if sha256(a.astype('<i8',copy=False).tobytes()).hexdigest()!=expected:
        raise ValueError('invalid observation digest: '+name)
    return a


def observations(path,name,entry):
    if name=='main':
        a,v,prices,_=load(path)
        sectors=unpack(path,'industry',(3,241,11,32),SECTORS)
        roster=entry['empires']
        for j,x in enumerate(roster):
            if not ((a[:,0,j,:8]==x['stock']).all() and (a[:,0,j,8:16]==x['net'][:8]).all()
                    and (sectors[:,0,j,:15]==x['initial']).all()):
                raise ValueError('inconsistent opening identities')
        contracts=unpack(path,'contracts',(3,241,11,63),CONTRACTS).reshape(3,241,11,7,9)
        if not np.array_equal(contracts[...,1:].sum(-2),a[...,28:36]):
            raise ValueError('ship split changed payments')
        target=np.concatenate((a[:,1:,:,:16],sectors[:,1:,:,:][:,:,:,[2,0]]),-1)
        return target,sectors[:,1:],contracts[:,1:],np.diff(v,axis=1)
    manifest='controls' if name=='external' else 'windows'
    item=json.loads((path/(manifest+'.json')).read_bytes())[name]
    if item['digest']!=LABELS[name]:
        raise ValueError('target archive changed')
    target=unpack(path,name,item['shape'],item['digest'])
    if name!='external':
        if (target[...,0]>=0).sum((0,1)).tolist()!=item['observations']:
            raise ValueError('visibility mismatch')
        return target,None,None,None
    if tuple(item['arms'])!=(*FURTHER,'ga25er'):
        raise ValueError('unexpected holdout order')
    fields=np.concatenate([unpack(path,key+'_sectors',(1,241,11,32),sha)
                           for key,sha in FURTHER.items()])
    if not np.array_equal(fields[:,1:,:,:][:,:,:,[2,0]],target[:2,:,:,16:18]):
        raise ValueError('external sector mismatch')
    return target,fields[:,1:],None,None


def check_labels(seats,target,fields):
    """Require whole missing rows, or exactly the basket known at the opening."""
    basket=np.asarray([seat['stock'] for seat in seats])>=0
    live=target[...,0]>=0
    known=basket&live[...,None]
    if not np.array_equal(target[...,:8]>=0,known):
        raise ValueError('partial resource observation')
    if (np.any(target[~live]!=-1) or np.any(target[...,:8][~known]!=-1)
            or np.any(target[...,8:16][~known&live[...,None]]!=0)
            or np.any(target[...,16:18][live]<0)):
        raise ValueError('invalid missing sentinel')
    if fields is not None:
        mask=fields[...,4:15]<0
        if (not live[:len(fields)].all() or (mask!=mask[...,:1]).any()
                or np.any(fields[...,4:15][mask]!=-1) or (fields[...,:4]<0).any()
                or (fields[...,16:]<0).any()):
            raise ValueError('incomplete industry record')


def references(seats,length):
    # Recreate the stage 55 development comparators. The additional anchored
    # version keeps the opening size, picks and stock ceilings for later dates.
    b=inputs(seats)
    live=b.stock.expand(3,-1,-1).clone()
    choices=torch.stack((b.traditions*0,b.traditions*0,b.traditions))
    size=torch.stack((b.initial[:,2]*0+100,b.initial[:,2]*0+100,b.initial[:,2]))
    trajectory=[]
    for _ in range(length):
        fee=tradition_cost(choices,torch.ones_like(size),size)
        adopt=(live[...,7]>=fee)&(choices<42)
        adopt[0]=False
        live[...,7]-=adopt*fee
        choices+=adopt
        live=(live+b.net[:,:8]).clamp_min(0)
        live[...,5].clamp_max_(1000*S)
        live[2]=torch.minimum(live[2],b.limit)
        trajectory.append(live.clone())
    return torch.stack(trajectory,1).numpy()


def measure(err,valid=None,unit=S):
    if valid is not None:
        err=err[valid]
    if not err.size:
        return {'n':0,'mae':None,'bias':None}
    e=err.astype(np.float64).ravel()/unit
    return dict(n=int(e.size),mae=round(float(np.mean(np.abs(e))),6),bias=round(float(np.mean(e)),6))


def vector(a):
    return np.asarray(a).round(3).tolist()


def resource_metrics(pred,target):
    valid=target>=0
    error=pred[None]-target
    score=measure(error,valid)
    score['end']=measure(error[:,-1],valid[:,-1])['mae']
    score['per_resource']=[measure(e,v)['mae'] for e,v in zip(error.T,valid.T)]
    return score


def sample_groups(seats,key,error,valid):
    labels=np.array([x[key] for x in seats])
    out={k:measure(error[:,:,labels==k],valid[:,:,labels==k]) for k in sorted(set(labels))}
    return out,round(float(np.mean([x['mae'] for x in out.values() if x['n']])),6)


def detailed(seats,x,target,fields=None,contracts=None,orders=None):
    obs=target[...,:8]
    valid=obs>=0
    error=x['stock'][None]-obs
    net=x['net'][None,...,:8]-target[...,8:16]
    score=resource_metrics(x['stock'],obs)
    score['net']=measure(net,valid)
    score['flows']=[measure(e,v) for e,v in zip(net.T,valid.T)]
    score['bias']=[measure(e,v)['bias'] for e,v in zip(error.T,valid.T)]
    score['at']={t:measure(error[:,t-1],valid[:,t-1])['mae']
                 for t in [1,12,60,120,180,240] if t<=x['stock'].shape[0]}
    score['arms']=[measure(e,v)['mae'] for e,v in zip(error,valid)]
    score['seats']=[measure(error[:,:,j],valid[:,:,j])['mae'] for j in range(len(seats))]
    for k in ('origin','authority'):
        score[k],score[k+'_macro']=sample_groups(seats,k,error,valid)
    growth=x['industry'][None,:,:,:][:,:,:,[2,0]]-target[...,16:18]
    score['size_worlds']=[measure(e,v,1) for e,v in zip(growth.T,(target[...,16:18]>=0).T)]
    score['sign_flips']=int(((np.sign(x['net'][None,...,:8])!=np.sign(target[...,8:16]))&valid).sum())
    score['empire_months']=int((obs[...,0]>=0).sum())
    score['stock_floor']=dict(predicted=int(((x['stock'][None]==0)&valid).sum()),
                              observed=int(((obs==0)&valid).sum()),
                              both=int(((obs==0)&(x['stock'][None]==0)&valid).sum()))
    score['funding_limited']=(x['funding']<S).sum((0,1)).tolist()
    score['unmet']=vector(x['unmet'].sum((0,1))/S)
    score['overflow']=vector(x['overflow'].sum((0,1))/S)
    score['actions']=x['counts'][-1].sum(0).tolist()
    score['bills']=vector(x['bills'].sum((0,1))/len(seats)/S)
    score['market']=vector(np.concatenate((x['trade'][...,:5].clip(min=0),
                                          (-x['trade'][...,:5]).clip(min=0)),-1).sum(0).mean(0)/S)
    if fields is not None:
        sector=x['industry'][None]-fields
        # Only workforce columns have missing sentinels. Column 15 is the
        # signed sum of the three research flows, including a possible deficit.
        known=np.ones_like(fields,dtype=bool)
        known[...,4:15]=fields[...,4:15]>=0
        score['sectors']=[measure(e,v,1 if i<15 else S) for i,(e,v) in enumerate(zip(sector.T,known.T))]
        score['sector_arms']=len(fields)
        scale=np.array([1]*15+[S]*17)
        def terminal(v):
            mask=known[:,-1]
            count=mask.sum((0,1))
            mean=(v*mask).sum((0,1))/count.clip(min=1)/scale
            return [val if n else None for val,n in zip(vector(mean),count)]
        score['end_industry']=terminal(x['industry'][-1])
        score['real_industry']=terminal(fields[:,-1])
    if orders is not None:
        score['real_trade']=vector(orders.sum(1).mean((0,1))/S)
        score['real_purchases']=vector(contracts[...,1:].sum(1).mean((0,1))/S)
        score['real_orders']=vector(contracts[...,0].sum(1).mean((0,1)))
    return score


def evaluate(path,name='main',scenarios=('full',),device='cuda',check=False,
             horizon=None,expect=None):
    entry=start(path,'main' if name=='external' else name)
    seats=entry['empires']
    length=entry['months']
    steps=length if horizon is None else horizon
    if steps<length:
        raise ValueError('must score every observed month')
    pred,seconds=timed(seats,steps,scenarios,device)
    receipt=digest(pred)
    if expect is not None and receipt!=expect:
        raise ValueError('forecast differs from the separately sealed run')
    if check:
        reference,cpu=timed(seats,steps,scenarios,'cpu')
        if not torch.equal(pred.cpu(),reference):
            raise ArithmeticError('different forecast on CPU')
    pred=pred[:,:length]
    # No label archive is opened until the projected history has been sealed.
    target,fields,contracts,orders=observations(path,name,entry)
    if target.shape[1:]!=(length,len(seats),18):
        raise ValueError('mismatched history dimensions')
    check_labels(seats,target,fields)
    refs=references(seats,length)
    results=dict(hash=receipt,seconds=seconds,cpu=cpu if check else None,year=entry['year'],
                 months=length,empires=len(seats),difficulty=entry['difficulty'],
                 forecast_months=steps,truth_arms=len(target),
                 blind_rows=steps*len(seats)*len(scenarios),device=torch.cuda.get_device_name()
                 if str(device).startswith('cuda') else 'cpu')
    detail={}
    schemes={}
    for n,base in zip(('constant','tradition_only','anchored'),refs):
        schemes[n]=resource_metrics(base,target[...,:8])
    for i,scheme in enumerate(scenarios):
        values={k:v.numpy() for k,v in split(pred[i].cpu()).items()}
        schemes[scheme]=resource_metrics(values['stock'],target[...,:8])
        schemes[scheme]['flows']=measure(values['net'][None,...,:8]-target[...,8:16],
                                         target[...,:8]>=0)['mae']
        if scheme=='full':
            detail=detailed(seats,values,target,fields,contracts,orders)
            detail['digest']=digest(pred[i:i+1])
            detail['versus']={}
            for j,n in enumerate(('constant','tradition_only','anchored')):
                delta=(np.abs(values['stock'][None]-target[...,:8])-np.abs(refs[j,None]-target[...,:8]))
                valid=target[...,:8]>=0
                detail['versus'][n]=dict(better=int(((delta<0)&valid).sum()),
                     worse=int(((delta>0)&valid).sum()),ties=int(((delta==0)&valid).sum()),
                     delta=[measure(delta[:,:,u],valid[:,:,u])['bias'] for u in range(len(seats))])
    results.update(schemes=schemes,detail=detail)
    return results
