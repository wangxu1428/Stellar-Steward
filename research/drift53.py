"""Separate archived next-month errors from ex-post reconciliation. No model updates."""
import collections
import json
import statistics
from pathlib import Path

SCALE=100000


def settle(opening, edits, net):
    amount=opening
    for x in edits:
        amount=max(0,amount+x)
    return max(0,amount+net)


def summary(rows):
    errors=[abs(v[0]) for v in rows]
    if not errors:
        return {'n':0}
    return dict(n=len(errors),miss=sum(x>0 for x in errors),
                over_001=sum(x>1000 for x in errors),over_01=sum(x>10000 for x in errors),
                over_1=sum(x>SCALE for x in errors),mae=round(statistics.mean(errors)/SCALE,6),
                max_error=max(errors)/SCALE,zero_flips=sum(int(x[1]) for x in rows))


def gpu_ledger(cases):
    """Repeated synthetic load using the exact same integer inputs. Excludes transfer."""
    import torch
    width=max(len(c[1]) for c in cases)
    data=torch.tensor([[s,*edits,*([0]*(width-len(edits))),net,actual] for s,edits,net,actual in cases],
                      device='cuda',dtype=torch.int64).T.contiguous()
    def apply(x):
        balance=x[0]
        for edit in x[1:-2]:
            balance=(balance+edit).clamp_min(0)
        return (balance+x[-2]).clamp_min(0)
    results=[]
    for multiple in (1,16,128):
        x=data.repeat(1,multiple)
        if not torch.equal(apply(x),x[-1]):
            raise ArithmeticError('integer transition mismatch')
        for _ in range(3):
            apply(x)
        ms=[]
        for _ in range(7):
            a,b=(torch.cuda.Event(enable_timing=True) for _ in range(2))
            a.record()
            for _ in range(30):
                apply(x)
            b.record()
            b.synchronize()
            ms.append(a.elapsed_time(b)/30)
        results.append(dict(repeated=multiple,items=x.shape[1],median_ms=statistics.median(ms),
                            items_per_s=round(1000*x.shape[1]/statistics.median(ms))))
    return dict(device=torch.cuda.get_device_name(),rows=len(cases),
                peak_mib=round(torch.cuda.max_memory_allocated()/2**20,3),times=results)


def audit(data, gpu=True):
    by_key=collections.defaultdict(list)
    by_trace=[]
    groups=collections.defaultdict(list)
    roll=collections.defaultdict(list)
    inputs=[]
    detail=[]
    keys=data['resources']
    if len(keys)!=len(set(keys)) or not keys:
        raise ValueError('bad resources')
    for ti,frames in enumerate(data['traces']):
        local=[]
        if len(frames)<2 or any(len(frame)!=len(keys) for frame in frames):
            raise ValueError('bad frame')
        for i,(pre,post) in enumerate(zip(frames,frames[1:])):
            for key,before,after in zip(keys,pre,post):
                stock,rate,rev,expense,forecast,_=before
                final,net,revenue,cost,_,edits=after
                # Only the archived prediction and scheduled actions feed this branch.
                pred=settle(stock,edits,forecast)
                err=final-pred
                row=(err,(final==0)!=(pred==0))
                local.append(row)
                by_key[key].append(row)
                groups['all'].append(row)
                groups['scheduled' if edits else 'no_edits'].append(row)
                groups['persistence'].append((final-settle(stock,edits,rate),
                                              (final==0)!=(settle(stock,edits,rate)==0)))
                groups['unclipped_flow'].append((net-forecast,False))
                groups['active' if any((net,rate,rev,expense,revenue,cost)) or edits else 'idle'].append(row)
                bucket=('both' if rev!=revenue and expense!=cost else 'income' if rev!=revenue
                        else 'expense' if expense!=cost else 'unchanged')
                groups[bucket].append(row)
                if err:
                    detail.append(dict(trace=ti,step=i+1,key=key,error=err/SCALE,
                                       flow_gap=(net-forecast)/SCALE,
                                       revenue_change=(revenue-rev)/SCALE,
                                       expense_change=(cost-expense)/SCALE,edits=len(edits)))
                # Ex post branch never supplies features or predictions.
                inputs.append((stock,edits,net,final))
                groups['retrospective'].append((final-settle(stock,edits,net),False))
        by_trace.append(summary(local))
        for h in (1,3,6,12,24,60):
            # Non-overlapping windows. Hold the opening flow fixed. No later predictions.
            for start in range(0,len(frames)-h,h):
                for k in range(len(keys)):
                    opening=frames[start][k]
                    pred=opening[0]
                    for j in range(1,h+1):
                        pred=settle(pred,frames[start+j][k][5],opening[4])
                    actual=frames[start+h][k][0]
                    roll[h].append((actual-pred,(actual==0)!=(pred==0)))
    if not inputs:
        raise ValueError('empty sample')
    return dict(resources={k:summary(v) for k,v in by_key.items()},traces=by_trace,
                groups={k:summary(v) for k,v in groups.items()},
                constant_rate={k:summary(v) for k,v in roll.items()},
                largest=sorted(detail,key=lambda x:-abs(x['error']))[:12],
                gpu=gpu_ledger(inputs) if gpu else None,release=False)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('out',type=Path)
    a=parser.parse_args()
    result=audit(json.loads(a.source.read_bytes()))
    with a.out.open('x',encoding='utf8') as f:
        json.dump(result,f,allow_nan=False,indent=2)
