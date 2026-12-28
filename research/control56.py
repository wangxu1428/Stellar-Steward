"""Unseen histories for testing the pre-existing event hypotheses separately from forecasts."""
import numpy as np
import torch
import json
from .cost55 import relocation,witnessed
from .reconcile56 import candidates,match
from .score56 import unpack
from .joint54 import S,metrics

DIGESTS={'ga25dr':'3f35fcfec1a5d673a5104e2427674771159c82adf9081dce554b690b718768c0',
         'ga25dg':'4ce1bb8c42bffe5f9ee8886165994de9da893a429dab3d1bcb697db89a35d193'}


def crosscheck(path,device='cuda'):
    panel=json.loads((path/'initial.json').read_bytes())
    extra=json.loads((path/'controls.json').read_bytes())['external']
    if tuple(extra['arms'][:len(DIGESTS)])!=tuple(DIGESTS):
        raise ValueError('holdout identity')
    real=unpack(path,'external',extra['shape'],extra['digest'])
    materials=torch.as_tensor(real[:2,:,:,:2],device=device)
    frames=[unpack(path,k+'_evidence',(1,240,11,35),v)[0] for k,v in DIGESTS.items()]
    x=torch.tensor(np.stack(frames),device=device)
    o=torch.tensor(panel['opening'],device=device)
    starts=x[...,[0,6]]
    target=x[...,[1,7]]
    net=x[...,[2,8]]
    construction=x[...,[3,9]]
    orbital=x[...,[4,10]]
    terraform=x[...,[5,11]]
    market=x[...,12:14]
    scope=x[...,14:23]
    paid=x[...,23:26]
    recorded=x[...,27:30]
    if not torch.equal(target,materials) or not torch.equal(starts[:,1:],target[:,:-1]):
        raise ValueError('misaligned control stocks')
    # Scope stores reference prices only on months with one of these two
    # material events. All other months must contain the two zero sentinels.
    price_month=(scope[...,4]!=0)|(scope[...,6]!=0)
    if not torch.equal(scope[...,7:9],x[...,33:35]*price_month[...,None]):
        raise ValueError('event period')
    if torch.any(scope[...,0]!=scope[...,1]):
        raise ValueError('unexpected population transfer imbalance')
    role=torch.arange(11,device=device)==0
    observed=(recorded[...,0]>0).long()
    def movement(incoming):
        energy,unity,ok=relocation(incoming,incoming,observed,role.long(),o[:,2],x[...,26])
        fee=(100+o[:,2]-100*(~role).long()).clamp_min(10)*(S//100)
        energy,_,hook=witnessed(energy,unity,ok,fee,x[...,26],recorded)
        return torch.stack((energy,energy*0),-1),hook
    nominal,_=movement(scope[...,0])
    moves,hook=movement(torch.where(paid[...,0]>0,paid[...,0],scope[...,0]))
    refund=x[...,30]+scope[...,2]+scope[...,3]
    returns=torch.stack((refund*0,refund),-1)
    diagnosis=torch.zeros_like(x[...,:10])
    diagnosis[...,6:10]=x[...,31:35]
    offers=candidates(scope,paid,diagnosis,scope[...,7:9])
    valid=(starts>=0)&(target>=0)
    base=starts+net+market-construction-orbital
    direct=base-terraform-moves
    hypothetical=direct+returns
    raw=target-hypothetical
    seen=match(raw,offers)
    delta=target-hypothetical.clamp_min(0)
    large=(delta.abs()>S)&valid
    unresolved=large&~seen.any(-1)
    what={}
    for label,z in [('billed',base),('paid',base-terraform-nominal),('owner_growth',direct),
                    ('refund_hypothesis',hypothetical)]:
        what[label]=metrics(target-z.clamp_min(0),valid)
    def n(v):
        return int(v.long().sum())
    candidates_mask=(returns>0)&valid
    stats=dict(groups=list(DIGESTS),variants=what,invoice=n(terraform>0),
               hook=n(hook),movement=n(moves>0),refund=n(candidates_mask),
               refund_exact=n(candidates_mask&(delta==0)),refund_joint=n(candidates_mask&seen.any(-1)),
               refund_increase=n(candidates_mask&(delta.abs()>(target-direct.clamp_min(0)).abs())),
               event_options=(offers.ne(0).sum((0,1,2,3))).tolist(),
               matched=(seen&large[...,None]).sum((0,1,2,3)).tolist(),
               ambiguous=n(large&(seen.sum(-1)>1)),unexplained=n(unresolved),
               lead=n(match(raw[:,:-1],offers[:,1:]).any(-1)&large[:,:-1]),
               lag=n(match(raw[:,1:],offers[:,:-1]).any(-1)&large[:,1:]),
               per_arm=large.sum((1,2,3)).tolist(),unmatched_by_arm=unresolved.sum((1,2,3)).tolist())
    indexes=unresolved.nonzero()
    stats['unmatched_rows']=torch.cat((indexes,delta[unresolved][:,None],raw[unresolved][:,None]),1).tolist()
    return stats
