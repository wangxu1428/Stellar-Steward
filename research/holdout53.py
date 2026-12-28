"""Forecast a separate, longitudinal telemetry panel without future budget inputs."""
import json
from pathlib import Path
import torch
from .drift53 import summary, SCALE


def project(past, opening, horizons, trend):
    # Four observed monthly flow readings up to and including the decision date.
    if past.shape[-1]!=4 or opening.shape!=past.shape[:-1]:
        raise ValueError('expected four readings and one opening per resource')
    step=past[...,-1]
    if trend:
        change=past[...,1:]-past[...,:-1]
        zero=torch.zeros_like(past[...,:2])
        step=step+torch.cat([zero,change],dim=-1).median(-1).values
    return (opening[...,None]+step[...,None]*horizons).clamp_min(0)


def explain(data,realized):
    """Separate diagnostic only. These realized flows cannot be used to make decisions."""
    keys=data['keys']
    x=torch.tensor([x[1] for x in data['rows']],device='cuda',dtype=torch.int64)
    actual=torch.tensor(realized,device='cuda',dtype=torch.int64)
    if x.shape[:2]!=actual.shape:
        raise ValueError('unaligned audit')
    pred=project(x[...,:4],x[...,4],torch.tensor([1],device='cuda'),True)[...,0]
    rebuilt=(x[...,4]+actual).clamp_min(0)
    target=x[...,5]
    residual=target-rebuilt
    wrong=(pred-target).abs()>SCALE
    tests={'large_forecast_error':wrong,'post_hoc_mismatch':residual!=0,
           'post_hoc_large':residual.abs()>SCALE,
           'forecast_large_reconciled':wrong & (residual.abs()<=SCALE),
           'forecast_large_not_reconciled':wrong & (residual.abs()>SCALE),
           'negative_residual':residual<(-SCALE),'positive_residual':residual>SCALE,
           'post_hoc_zero_flip':(target==0)!=(rebuilt==0)}
    return {k:dict(zip(keys,mask.sum(0).tolist(),strict=True),total=int(mask.sum())) for k,mask in tests.items()}


def counterexamples(data,realized):
    """Export only lab sequence numbers, never account identities or raw logs."""
    keys=data['keys']
    if len(data['rows'])!=len(realized):
        raise ValueError('unaligned audit')
    rows=[]
    for i,((year,group),flows) in enumerate(zip(data['rows'],realized,strict=True)):
        for key,values,net in zip(keys,group,flows,strict=True):
            shifts=sorted([0,0]+[values[j+1]-values[j] for j in range(3)])
            opening,actual=values[4:6]
            prediction=max(0,opening+values[3]+shifts[2])
            residual=actual-max(0,opening+net)
            if abs(prediction-actual)>SCALE:
                rows.append(dict(panel=i,year=year,resource=key,
                                 forecast_error=(actual-prediction)/SCALE,
                                 unexplained=residual/SCALE,
                                 category='ledger' if abs(residual)>SCALE else 'flow'))
    return sorted(rows,key=lambda x:-abs(x['unexplained']))


def report(data):
    years=[x[0] for x in data['rows']]
    keys=data['keys']
    horizon=data['horizons']
    x=torch.tensor([x[1] for x in data['rows']],device='cuda',dtype=torch.int64)
    steps=torch.tensor(horizon,device='cuda',dtype=torch.int64)
    if x.shape!=(len(years),len(keys),5+len(horizon)):
        raise ValueError('incomplete input')
    predictions=[project(x[...,:4].contiguous(),x[...,4].clone(),steps,use_trend)
                 for use_trend in (False,True)]
    target=x[...,5:]
    def compare(pred):
        err=(target-pred).tolist()
        reverse=((target==0)!=(pred==0)).tolist()
        def at(i,cols,rows):
            return summary([(err[j][k][i],reverse[j][k][i]) for j in rows for k in cols])
        group=range(len(years))
        columns=range(len(keys))
        return {months:dict(total=at(i,columns,group),
                    by_resource={k:at(i,[index],group) for index,k in enumerate(keys)},
                    by_year={y:at(i,columns,[k for k,z in enumerate(years) if z==y]) for y in sorted(set(years))})
                for i,months in enumerate(horizon)}
    # A scalar independent check of all predicted balances and sign changes.
    for (year,block),plain,trend in zip(data['rows'],predictions[0].tolist(),predictions[1].tolist()):
        for row,p,t in zip(block,plain,trend):
            delta=sorted([0,0]+[row[i+1]-row[i] for i in range(3)])[2]
            for j,h in enumerate(horizon):
                if (p[j]!=max(0,row[4]+h*row[3]) or
                        t[j]!=max(0,row[4]+h*(row[3]+delta))):
                    raise ArithmeticError('prediction changed')
    return dict(years=years,unit=SCALE,device=torch.cuda.get_device_name(),
                persistence=compare(predictions[0]),trend=compare(predictions[1]),
                independent_galaxies=1,training_clearance=False)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('data',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--actual',type=Path)
    args=parser.parse_args()
    data=json.loads(args.data.read_bytes())
    result=report(data)
    if args.actual:
        realized=json.loads(args.actual.read_bytes())
        result['post_hoc']=explain(data,realized)
        result['cases']=counterexamples(data,realized)
    with args.out.open('x') as f:
        json.dump(result,f,allow_nan=False)
