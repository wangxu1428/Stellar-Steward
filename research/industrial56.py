"""Autonomous numerical stress test. Emit forecasts before loading any historical labels."""
from hashlib import sha256
from pathlib import Path
import json
import lzma
import time
import torch
from .production56 import S,inputs,accounts,close
from .markets56 import clear
from .planning56 import BILLS,SCENARIOS,init,pay,progress,staff,preview

COUNTS=('surface_start','finished','fleet_start','ships','colony_start','in_transit','developing',
        'colonies','support_start','support','claim_start','outposts','network_start','network',
        'base_start','bases','army','leaders','techs','picks','stress')
SLICES={'stock':8,'net':11,'industry':32,'trade':8,'bills':len(BILLS)*8,'unmet':8,
        'overflow':8,'funding':3,'counts':len(COUNTS),'science':3,'prices':5}
WIDTH=sum(SLICES.values())


def split(trace):
    if trace.shape[-1]!=WIDTH:
        raise ValueError('unsupported schema')
    result=dict(zip(SLICES,torch.split(trace,tuple(SLICES.values()),-1),strict=True))
    result['bills']=result['bills'].unflatten(-1,(len(BILLS),8))
    return result


def digest(t):
    return sha256(t.contiguous().cpu().numpy().astype('<i8',copy=False).tobytes()).hexdigest()


def start(path,name):
    # No path or history is passed to simulate().
    path=Path(path)
    file=next((path/k for k in ('opening-flags.xz','opening-market.xz','starts.xz')
               if (path/k).is_file()),path/'opening-flags.xz')
    raw=json.loads(lzma.decompress(file.read_bytes()))
    return raw[name]


def verify(b,s):
    issues=torch.stack([
        s.surface_start-s.finished-(s.site_clock>0).sum(1),
        s.fleet_start-s.ships-(s.ship_work==1).sum(1),
        s.colony_start-s.colonies-s.in_transit-s.developing-(s.ship_work==2).sum(1),
        s.support_start-s.support-(s.ship_work==3).sum(1),
        s.network_start-s.network-(s.station_wait>0).long(),
        s.base_start-s.bases-(s.base_wait>0).long(),
        s.claim_start-s.outposts-(s.outpost_wait>0).long(),
        s.population-s.jobs.sum(1),
        s.worlds-b.worlds-s.colonies,
        (s.jobs[:,:8]-s.slots).clamp_min(0).sum(1),
        (-s.jobs).clamp_min(0).sum(1),
        ((s.stock<0)|(s.stock>b.limit)|(~b.valid&(s.stock!=0))).sum(1),
        ((s.site_clock==0)!=(s.site_work==0)).sum(1),
        ((s.ship_clock==0)!=(s.ship_work==0)).sum(1),
        (s.network_start-s.outposts-1).clamp_min(0)
    ],1)
    return issues.abs()


def month(b,s,f,strict=True):
    s.elapsed+=1
    before=s.stock
    preview(b,s,f)
    market=clear(b,s,before,f)
    ready=before+market
    balance,bills=pay(b,s,f,ready.clone())
    net,fields,ratios=accounts(b,s,balance,f)
    s.net=net[:,:8]
    s.stock,unmet,overflow=close(balance,s.net,b.limit)
    arrived=progress(s)
    staff(b,s,f,arrived,net,unmet)
    if strict:
        cash=before+market-bills.sum(1)
        discrepancy=cash+s.net+unmet-overflow-s.stock
        errors=torch.cat((verify(b,s),discrepancy.abs(),(cash-balance).abs(),
                          (-cash).clamp_min(0),(-bills).clamp_min(0).sum(1),
                          (-ratios).clamp_min(0),(ratios-S).clamp_min(0)),1)
    else:
        errors=None
    metadata=torch.stack((s.worlds,b.naval+s.naval_gain,s.size,b.military+s.ships,
                          s.population),1)
    counts=torch.stack([getattr(s,k) for k in COUNTS],1)
    # Payroll and seats describe the end-of-period state. Flow describes the
    # period just settled, before production from new capacity can begin.
    record=torch.cat((s.stock.masked_fill(~b.valid,-1),net,metadata,s.jobs,fields,
                      market,bills.flatten(1),unmet,overflow,ratios,counts,s.research,s.book),1)
    return record,errors


@torch.inference_mode()
def simulate(seats,months,scenarios=('full',),device='cuda',strict=True):
    if not isinstance(months,int) or not 1<=months<=240:
        raise ValueError('finite evaluation horizon')
    if not scenarios or len(set(scenarios))!=len(scenarios):
        raise ValueError('repeated or empty policy')
    people=list(seats)
    b=inputs(people*len(scenarios),device)
    labels=[v for v in scenarios for _ in people]
    s,f=init(b,labels)
    # A second packed copy of all 240 months can exhaust the isolated GPU
    # budget. Write each result in its final layout and keep only the first
    # failing month for every invariant.
    records=b.stock.new_empty((len(scenarios),months,len(people),WIDTH))
    first=None
    for t in range(months):
        r,e=month(b,s,f,strict)
        records[:,t].copy_(r.reshape(len(scenarios),len(people),WIDTH))
        if strict:
            if first is None:
                first=torch.full_like(e,months)
            first=torch.where((first==months)&(e!=0),t,first)
    if strict and (first!=months).any():
        index=(first!=months).nonzero()[:5]
        issues=torch.cat((first[index[:,0],index[:,1],None],index),1)
        raise ArithmeticError('invariant (step,row,channel) '+str(issues.tolist()))
    return records


def timed(seats,months,scenarios,device='cuda',strict=True):
    if str(device).startswith('cuda'):
        torch.cuda.synchronize()
    before=time.perf_counter()
    pred=simulate(seats,months,scenarios,device,strict)
    if pred.is_cuda:
        torch.cuda.synchronize()
    return pred,time.perf_counter()-before
