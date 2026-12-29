"""A bounded industrial projection from an opening payroll, in 1/100000 units.

This module has no file reader, observation history, reward or learned policy.
Rows are independent. Budget buckets refer to lab.industry56.SECTORS.
"""
from types import SimpleNamespace
import torch
from .ledger54 import S
from .doctrine56 import rates

BASKET=('energy','minerals','food','consumer_goods','alloys','influence','trade','unity')
SEATS=10
RESOURCES=11
FIELDS=32
INPUTS={'authority','origin','stock','cash','initial','net','traditions','conversion',
        'bonus','vacancies','shipyards','ship_wait','site_wait','starbases','base_limit'}


def inputs(seats,device='cpu'):
    if not seats or any(set(d)-{'market','doctrine'}!=INPUTS for d in seats):
        raise ValueError('only opening values may enter the economy')
    specs={'stock':(8,),'cash':(2,18,RESOURCES),'net':(RESOURCES,),'initial':(15,),
           'conversion':(8,),'vacancies':(8,),'bonus':(),'shipyards':(),'ship_wait':(),
           'site_wait':(),'starbases':(),'base_limit':(),'traditions':()}
    batch={}
    for k,shape in specs.items():
        raw=torch.as_tensor([x[k] for x in seats])
        if raw.shape!=(len(seats),*shape) or raw.dtype!=torch.int64:
            raise ValueError('opening type or shape '+k)
        if k not in ('net','stock') and (raw<0).any():
            raise ValueError('negative opening field '+k)
        batch[k]=raw
    b=SimpleNamespace(**batch)
    market=torch.as_tensor([x.get('market',[30,0,0,0,0,0]) for x in seats])
    if (market.dtype!=torch.int64 or market.shape!=(len(seats),6) or
            ((market[:,0]<5)|(market[:,0]>95)).any() or
            ((market[:,1:]< -80*S)|(market[:,1:]>400*S)).any()):
        raise ValueError('opening market')
    b.fee=market[:,:1]
    b.depth=market[:,1:]
    b.valid=b.stock>=0
    if (b.stock< -1).any() or (~b.valid[:,[0,1,2,4,5,6,7]]).any():
        raise ValueError('unexpected stock mask')
    if (b.initial[:,:2]<0).any() or (b.initial[:,0]<1).any() or (b.initial[:,4]<1).any():
        raise ValueError('inactive seat')
    if not torch.equal(b.initial[:,5:15].sum(1),b.initial[:,4]):
        raise ValueError('payroll size')
    if not torch.equal((b.cash[:,0]-b.cash[:,1]).sum(1),b.net):
        raise ValueError('opening budget does not close')
    if (b.cash[...,:8].sum((1,2))[~b.valid]!=0).any() or (b.conversion[~b.valid]!=0).any():
        raise ValueError('unsupported currency appears in budget')
    if (b.bonus>1).any() or (b.conversion>S).any():
        raise ValueError('unexpected modifier')
    if (b.initial>10**6).any() or (b.cash>10**11).any() or (b.stock>10**13).any():
        raise ValueError('exceeds fixed-point test domain')
    b.hive=~b.valid[:,3]
    b.machine_origin=torch.tensor([x['origin']=='origin_mechanists' for x in seats])
    b.population=b.initial[:,4]
    b.jobs=b.initial[:,5:15]
    b.worlds=b.initial[:,0]
    b.naval=b.initial[:,1]
    b.military=b.initial[:,3]
    b.cost=100-40*b.bonus
    flags=torch.as_tensor([x.get('doctrine',[0]*16) for x in seats])
    if (flags.dtype!=torch.int64 or flags.shape!=(len(seats),16) or
            (flags<0).any() or (flags>8).any() or (flags[:,0]>3).any() or
            (flags[:,[1,2,3,4,5,14,15]]>1).any()):
        raise ValueError('invalid institution fields')
    for name,v in vars(rates(flags,b.bonus)).items():
        setattr(b,name,v)
    b.expansionist=(flags[:,2]>0)&(b.bonus>0)
    # Additive difficulty allowance. Influence alone is a fixed cap. Do not
    # destroy existing stores if the snapshot implies a larger unknown capacity.
    cap=torch.tensor([25000,15000,15000,15000,15000,1000,50000,10**7])*S
    extra=(10000*S)*b.bonus[:,None]*torch.tensor([1,1,1,1,1,0,1,0])
    b.limit=torch.maximum(b.stock,cap+extra)
    b.limit[:,5]=1000*S
    b.stock=b.stock.clamp_min(0)
    b.service=b.cash[:,1,11].clone()
    b.pressure=(b.cash[:,0,:,6].sum(1)-b.cash[:,0,15,6]-
                b.cash[:,1,:,6].sum(1)+b.cash[:,1,15,6])
    return SimpleNamespace(**{k:v.to(device) for k,v in vars(b).items()})


def capacity_ratio(available,needed):
    # Never grant positive output to unfunded transforming activities.
    amount=available.clamp_min(0).minimum(needed)
    return torch.where(needed>0,amount*S//needed.clamp_min(1),S)


def available_inputs(flow,stock):
    # No circular credit. Exclude all transforming activities and downstream
    # policy receipts before reserving mandatory recurring charges.
    net=flow[:,0,:,:8]-flow[:,1,:,:8]
    return stock+net.sum(1)-net[:,3:6].sum(1)-net[:,7]-net[:,15]


def fund(flow,stock,start,end,available=None):
    """Fund a processing stage from settled upstream inputs only."""
    group=flow[:,:,start:end]
    needed=group[:,1,:,:8].sum(1)
    room=available_inputs(flow,stock) if available is None else available
    ratio=capacity_ratio(room,needed)
    fraction=ratio.amin(-1)
    # Round outputs down, payments up and never charge more than available.
    # For competing firms, split the paid group total using cumulative shares.
    income=group[:,0]*fraction[:,None,None]//S
    acc=(group[:,1].cumsum(1)*fraction[:,None,None]+S-1)//S
    charges=torch.cat((acc[:,:1],acc[:,1:]-acc[:,:-1]),1)
    flow[:,0,start:end]=income
    flow[:,1,start:end]=charges
    if available is not None:
        available.add_((income-charges)[:,:,:8].sum(1))
    return fraction


def payroll(b,s,freeze):
    # Zero-base buckets stay at their opening value. Never divide a worker's
    # wages by a future number of employees.
    f=b.cash.clone()
    denom=b.jobs.clamp_min(1)
    staff=torch.where(b.jobs>0,s.jobs,denom)
    f[:,:,:10]=f[:,:,:10]*staff[:,None,:,None]//denom[:,None,:,None]
    f[:,:,10]=f[:,:,10]*s.population[:,None,None]//b.population[:,None,None]
    # A new merchant with no initial wage uses a declared scenario rate.
    first_trader=(b.jobs[:,7]==0)*s.jobs[:,7]
    f[:,0,7,6]+=first_trader*(14+10*b.bonus)*S//100
    f[:,1,7,3]+=first_trader*2*S*(~b.hive)//100
    f[:,1,7,1]+=first_trader*4*S*b.hive//100
    # Apply productivity only to payroll, not to fixed income or stored goods.
    f[:,0,:8]=f[:,0,:8]*(S+s.productivity[:,None,None])//S
    if hasattr(s,"yard"):
        s.yard.adjust(b,s,f)
    # Explicit ablations preserve the anchor month and freeze one marginal link.
    f[:,:,3:5]=torch.where(freeze.processing[:,None,None,None],b.cash[:,:,3:5],f[:,:,3:5])
    f[:,1,5]=torch.where(freeze.research_cost[:,None],b.cash[:,1,5],f[:,1,5])
    specialists=(s.jobs[:,3:8]-b.jobs[:,3:8]).sum(1)+s.jobs[:,9]-b.jobs[:,9]
    f[:,1,10,3]+=specialists*200*(~b.hive)
    f[:,:,10,3]=torch.where(freeze.households[:,None],b.cash[:,:,10,3],f[:,:,10,3])
    return f


def service(b,s,f,freeze):
    # New corvette-equivalents incur costs separately from observed ship bills,
    # which also include existing civilian ships. No capital charge here.
    ships=s.ships*b.cost
    if hasattr(s,"yard"):
        ships-=s.yard.special*b.cost
        f[:,1,11,:8]+=s.yard.bill
    f[:,1,11,0]+=ships*1050+s.support*b.cost*1000+8*S*s.in_transit
    f[:,1,11,4]+=ships*350
    f[:,1,11,6]+=ships*250
    if hasattr(s,"navy"):
        f[:,1,11,:8]+=s.navy.extra(b,s,freeze.upkeep)
    if hasattr(s,"realm"):
        s.realm.charge(b,s,f)
    f[:,1,11]=torch.where(freeze.upkeep[:,None],b.service,f[:,1,11])
    # A station bundle represents several deposits. Survey and payments live
    # in the queue model. Grand Admiral affects extraction on finished sites.
    stations=s.network*(1+b.bonus)
    f[:,0,12,1]+=stations*4*S
    f[:,0,12,0]+=stations*2*S
    f[:,0,12,8:]+=stations[:,None]*S//2
    f[:,1,12,0]+=(s.outposts+2*s.network+3*s.bases)*S
    f[:,1,13,0]+=(s.power+4*s.colonies)*S
    f[:,1,14,7]+=s.leaders*2*S
    f[:,0,14,5]+=s.naval_gain.clamp_max(150)*S//75
    f[:,1,16,6]+=(6*s.colonies+s.network)*S
    f[:,1,17,0]+=s.developing*8*S
    # Newly founded worlds add administrative and household demand. Employees
    # themselves are transferred inside the conserved population pool.
    f[:,1,17,3]+=s.colonies*2*S*(~b.hive)
    f[:,1,17,2]+=s.colonies*2*S*b.hive
    return f


def convert(f,b,freeze):
    # Convert the available trade only once. Respect the opening rounding
    # convention and production timing via a fixed, measured initial offset.
    inc=f[:,0,:,6].sum(1)-f[:,0,15,6]
    exp=f[:,1,:,6].sum(1)-f[:,1,15,6]
    original=b.cash[:,1,15,6]
    amount=(original+inc-exp-b.pressure).clamp_min(0)
    amount=torch.where(freeze.trade,original,amount)
    f[:,1,15,6]=amount
    change=(amount-original)[:,None]*b.conversion
    receipts=b.cash[:,0,15,:8]+torch.div(change,S,rounding_mode='trunc')
    f[:,0,15,:8]=torch.where((amount==0)[:,None]&(original>0)[:,None],
                              0,receipts.clamp_min(0))
    return inc


def accounts(b,s,stock,freeze):
    flow=service(b,s,payroll(b,s,freeze),freeze)
    if hasattr(s,"realm"):
        s.realm.income(b,s,flow)
    room=available_inputs(flow,stock)
    production=fund(flow,stock,3,5,available=room)
    labs=fund(flow,stock,5,6,available=room)
    trading=fund(flow,stock,7,8,available=room)
    generated=convert(flow,b,freeze)
    net=(flow[:,0]-flow[:,1]).sum(1)
    inc,exp=flow.unbind(1)
    fields=torch.stack((net[:,8:].sum(1),exp[:,5,3],exp[:,5,1],exp[:,5,6],
                        exp[:,3,1],exp[:,4,1],inc[:,3,3],inc[:,4,4],exp[:,11,0],exp[:,11,4],
                        generated,exp[:,15,6],inc[:,15,6],exp[:,16,6],inc[:,12,1],
                        exp[:,10,3],exp[:,13,0]),1)
    return net,fields,torch.stack((production,labs,trading),1)


def close(stock,net,limits):
    raw=stock+net
    missing=(-raw).clamp_min(0)
    overflow=(raw-limits).clamp_min(0)
    return raw+missing-overflow,missing,overflow
