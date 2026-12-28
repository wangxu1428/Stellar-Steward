"""Retrospective monthly accounting. These inputs are forbidden in autonomous runs."""
import json
import lzma
import numpy as np
import torch
from .frozen55 import baseline, fingerprint
from .joint54 import load, metrics, S, KEYS, bound, carry

FROZEN='5c7b7d0cb4e45e21c466404a0e34a84c6eaf5fec5ede7a053c5f99b6a8e550be'


def inputs(path,device):
    def read(name,shape,dtype='<i8'):
        buf=lzma.decompress((path/(name+'.xz')).read_bytes())
        return np.frombuffer(buf,dtype=dtype).reshape(shape).copy()
    initial=json.loads((path/'initial.json').read_bytes())
    entries=json.loads((path/'manifest.json').read_bytes())
    if initial['seed']!=entries[0]['seed']:
        raise ValueError('opening mismatch')
    a,v,p,_=load(path)
    charges=read('charges',(33,3,11,241)).transpose(1,3,2,0)
    if not np.array_equal(charges[...,:8],a[...,28:36]):
        raise ValueError('project ledger changed')
    return [torch.as_tensor(x,device=device) for x in (a,v,p,charges,initial['opening'],
            read('interrupt',(3,240,11),'u1'),read('recruits',(3,240,11,2)),
            read('matched',(3,240,11),'u1'),read('witness',(3,240,11,3)))]


def relocation(incoming,outgoing,events,player,modifier,exempt):
    # Grand Admiral discount and this seed's founder trait are price hypotheses.
    accepted=(incoming>0)&(incoming==outgoing)&(events==1)&(incoming<=100)
    rate=(100+modifier-100*(player==0)).clamp_min(10)
    energy=torch.where(accepted,incoming*rate*(S//100),0)
    unity=torch.where(exempt==1,0,energy//10)
    return energy,unity,accepted


def tradition_cost(n,adopted,size):
    # Completion can append a free finisher at the same time as a paid pick.
    price=(300+(8*n.double()).pow(1.8))*(1+(size-100).clamp_min(0).double()*.002)
    return torch.where((adopted>0)&(size>=0),(price*S).round().long(),0)


def witnessed(energy,unity,ok,fee,exempt,witness):
    day,de,du=witness.unbind(-1)
    # The hook observes a balance, not a receipt. Require a feasible single
    # transfer and two independent channels, or one-person rounding if exempt.
    pair=(exempt==0)&(de==10*du)
    free=(exempt==1)&(du==0)&((energy-de).abs()<=fee)
    mask=ok&(day>1)&(de>0)&(de<=100*fee)&(de%fee==0)&(pair|free)
    return torch.where(mask,de,energy),torch.where(mask,du,unity),mask


def components(z,opening,interrupt,recruits,pairs,witness=None):
    c=z[:,1:]
    moves=torch.zeros_like(c[...,:8])
    delta=c[...,24]-c[...,25]
    paired=pairs.bool()
    balanced=(delta.sum(-1)==0)&((delta!=0).sum(-1)==2)&(paired.sum(-1)==1)
    if (paired&(~balanced[...,None]|(delta<=0)|(c[...,25]!=0)|(c[...,28]!=1))).any():
        raise ValueError('invalid split transfer')
    outgoing=torch.where(paired,c[...,24],c[...,25])
    energy,unity,ok=relocation(c[...,24],outgoing,c[...,28],c[...,29],opening[...,2],c[...,26])
    if witness is not None:
        fee=(100+opening[...,2]-100*(c[...,29]==0)).clamp_min(10)*(S//100)
        energy,unity,_=witnessed(energy,unity,ok,fee,c[...,26],witness)
    moves[...,0],moves[...,7]=energy,unity
    traditions=torch.zeros_like(moves)
    traditions[...,7]=tradition_cost(c[...,31],c[...,30],z[:,:-1,...,27])
    hires=torch.zeros_like(moves)
    hires[...,7]=recruits[...,1]*S
    # Refund sensitivity only. Never infer cancellation by matching a stock discrepancy.
    refunds=c[...,16:24]*interrupt[...,None]
    return c[...,8:16],moves,refunds,traditions,hires,ok


def analyze(data,details=False):
    a,v,p,z,o,interrupt,recruits,pairs,witness=data
    err,gross,valid,target=baseline(a,v,p)
    if fingerprint(err,valid)!=FROZEN:
        raise ValueError('wrong 54 cohort')
    plain=components(z,o,interrupt,recruits,pairs)[1]
    orbital,moves,refunds,trad,hires,ok=components(z,o,interrupt,recruits,pairs,witness)
    c=z[:,1:]
    bills=orbital+moves+trad+hires
    variants={'baseline':0,'stations':orbital,'migration_prior':orbital+plain,'migration':orbital+moves,
              'traditions':orbital+moves+trad,'costs':bills,'refund_scenario':bills-refunds}
    stats={}
    for name,cost in variants.items():
        residual=target-bound(gross-cost,KEYS)
        stats[name]={k:metrics(residual[...,i],valid[...,i]) for i,k in enumerate(KEYS)}
        stats[name]['all']=metrics(residual,valid)
    without=target-bound(gross-bills,KEYS)
    mask=valid[...,:2]&(err[...,:2].abs()>S)
    r={'variants':stats,'unbalanced':int((c[...,24]!=c[...,25]).sum()),
       'moves':int(ok.sum()),'waived':int((ok&(c[...,26]==1)).sum()),
       'split':int(pairs.sum()),'split_exact':int(((without[...,0]==0)&pairs.bool()).sum()),
       'witness_adjustments':int((plain[...,0]!=moves[...,0]).sum()),
       'hires':int(recruits[...,0].sum()),'tradition_months':int((c[...,30]>0).sum()),
       'refund_mineral':int((refunds[...,1]>0).sum()),
       'refund_exact':int(((refunds[...,1]>0)&(without[...,1]==refunds[...,1])).sum())}
    for key,x in [('costs',without),('refund_scenario',residual)]:
        group=x[...,:2][mask]
        base=err[...,:2][mask]
        r[key]=dict(exact=int((group==0).sum()),within=int((group.abs()<=S).sum()),
                    unresolved=int((group.abs()>S).sum()),worse=int((group.abs()>base.abs()).sum()),
                    new=int(((x[...,:2].abs()>S)&~mask&valid[...,:2]).sum()))
    steps=torch.stack([gross-a[:,:-1,:,:8]-k for k in (0,bills,bills-refunds)])
    history=carry(a[:,0,:,:8],steps)
    r['history']={n:[metrics(s-a[:,n,:,:8],valid[:,n-1]) for s in states] for n,states in history.items()}
    if details:
        def gather(x):
            return x[...,:2][mask][:,None]
        rows=torch.cat([mask.nonzero(),*[gather(x) for x in (err,orbital,moves,refunds,without,residual)]],1)
        return r,rows.cpu().numpy().astype('<i8')
    return r
