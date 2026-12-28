"""Explicit price hypotheses from opening institutions and filled council seats."""
from types import SimpleNamespace
import torch
from .ledger54 import S


def rates(flags,bonus):
    # Percentages of the unmodified hull or colony ship cost, and flat
    # expected prices for a one-jump outpost. Distance is not inferred by
    # finding a price that best matches the observed influence charge.
    (xeno,swarm,stance,reach,dominion,architecture,frontier,advisor,
     exp1,exp2,exp3,peace,peace2,chosen,standard,adopt)=flags.unbind(-1)
    build=100-40*bonus-25*swarm+5*peace+10*peace2-10*chosen
    colony=build-25*frontier-10*advisor-50*standard
    leader=10*exp1+15*exp2+20*exp3  # half-percent units
    reach_cost=200-40*xeno-100*swarm-20*reach-40*dominion-leader
    materials=200-20*stance-leader
    return SimpleNamespace(hull=build.clamp_min(10),colonizer=colony.clamp_min(10),
                           adjacent=(75*reach_cost.clamp_min(20)//200)*S,
                           outpost=(100*materials.clamp_min(20)//200)*S,
                           construction=100-15*architecture,
                           development=(2400+99+25*adopt)//(100+25*adopt))


def validation(path,device='cuda'):
    """Individual orders from the development archives. No held-out spending inputs."""
    from .industrial56 import start
    from .score56 import unpack,CONTRACTS
    from .cost55 import inputs
    import json
    meta=json.loads((path/'officials.json').read_bytes())
    if list(meta['shape'])!=[3,241,11,16] or meta['digest']!=OFFICIALS:
        raise ValueError('wrong official history')
    data=unpack(path,'officials',meta['shape'],OFFICIALS)
    history=torch.tensor(data,device=device)
    seats=start(path,'main')['empires']
    first=torch.tensor([k['doctrine'] for k in seats],device=device)
    if not torch.equal(history[:,0],first[None].expand_as(history[:,0])):
        raise ValueError('different officials on day one')
    bonus=torch.tensor([k['bonus'] for k in seats],device=device)
    hive=torch.tensor([k['stock'][3]<0 for k in seats],device=device)
    work=unpack(path,'contracts',(3,241,11,63),CONTRACTS)
    projects=torch.tensor(work[:,1:],device=device).unflatten(-1,(7,9))
    separate=inputs(path,device)[3][:,1:]
    if not torch.equal(projects[...,1:].sum(-2),separate[...,:8]):
        raise ValueError('changed procurement')
    output={}
    for label,flags in (('base',torch.zeros_like(first)),('opening',first),
                        ('prior',history[:,:-1]),('end_check',history[:,1:])):
        p=rates(flags,bonus)
        col=projects[...,2,:]
        escort=projects[...,3,:]
        bundle=torch.stack((2+3*hive.long(),2*(~hive),2*torch.ones_like(bonus)),-1)
        amounts=(p.colonizer[...,None]*bundle)*S
        check=(col[...,3:6]-amounts).abs().sum(-1)
        scope=col[...,0]==1
        extra=(escort[...,5]-p.hull*S).abs()
        support=escort[...,0]==1
        claim=separate[...,12]>0
        metal=(separate[...,12]-p.outpost).abs()
        price=(separate[...,13]-p.adjacent).abs()
        def stats(error,valid):
            v=error[valid]
            return dict(n=v.numel(),exact=int((v==0).sum()),
                        mae=round(float(v.double().mean())/S,5) if v.numel() else None)
        output[label]=dict(colony=stats(check,scope),support=stats(extra,support),
                           outpost_alloy=stats(metal,claim),one_jump=stats(price,claim))
    return output


OFFICIALS='96c79a72d8dd8dd6cf0b9fb6574a13c986e43ea21b6febe0f70d34cf0cf09006'
