"""Compare numeric encodings around observed script-value thresholds, without model data."""
from collections import Counter
from fractions import Fraction
import json
import operator
import sys

OPS={'<':operator.lt,'<=':operator.le,'>':operator.gt,'>=':operator.ge,'!=':operator.ne}
SCALE=100000


def histogram(db):
    rows=Counter()
    for op,value in db.execute("""SELECT op,measured FROM scalar_checks JOIN node USING(fid,n)
                                   WHERE role='comparison'"""):
        fixed=Fraction(value)*SCALE
        if fixed.denominator!=1 or op not in OPS:
            raise ValueError('not a five-place observation')
        rows[op,fixed.numerator]+=1
    if not rows:
        raise ValueError('empty input')
    return sorted((k,n,v) for (k,n),v in rows.items())


def run(torch,rows,device):
    values=torch.tensor([v for _,v,_ in rows],device=device,dtype=torch.int64)
    weight=torch.tensor([count for _,_,count in rows],device=device,dtype=torch.int64)
    result={}
    for step in (1,1000,SCALE):
        raw=values[:,None]+torch.tensor([-step,0,step],device=device)
        rhs=values[:,None]
        def compare(x,y):
            answer=torch.zeros_like(raw,dtype=torch.bool)
            for k,op in OPS.items():
                mask=torch.tensor([label==k for label,_,_ in rows],device=device)
                answer|=mask[:,None]&op(x,y)
            return answer
        truth=compare(raw,rhs)
        stats={}
        for key in ('float64','float32','bfloat16','float16'):
            dtype=getattr(torch,key)
            left=(raw.double()/SCALE).to(dtype)
            right=(rhs.double()/SCALE).to(dtype)
            changed=truth!=compare(left,right)
            invalid=~torch.isfinite(left)|~torch.isfinite(right)
            stats[key]=dict(flips=int((changed*weight[:,None]).sum()),
                            nonfinite=int((invalid*weight[:,None]).sum()))
        result[str(step)]=stats
    return dict(sites=int(weight.sum()),per_step=int(weight.sum())*3,steps=result)


if __name__=='__main__':
    import torch
    if 'A100' not in torch.cuda.get_device_name():
        raise RuntimeError('expected A100')
    torch.cuda.set_per_process_memory_fraction(.025)
    with torch.inference_mode():
        r=run(torch,json.load(sys.stdin),'cuda')
    print(json.dumps(dict(device=torch.cuda.get_device_name(),peak=torch.cuda.max_memory_allocated(),**r)))
