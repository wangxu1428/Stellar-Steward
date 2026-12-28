"""Independent CPU continuation audit for a trusted local A100 training checkpoint."""
import json
import numpy as np
import torch
from safetensors.torch import load_file
if __package__:
    from . import refine31 as r
else:
    import refine31 as r
f=r.f


def audit(net,c,h):
    # Re-evaluate the horizon with 24 actual extra months: forced diversion on
    # every path, including the baseline. Remove the training terminal estimate.
    x=torch.as_tensor(c)
    idx=torch.full((len(c),),4,dtype=torch.long)
    t=tuple(torch.as_tensor(z) for z in f.structure())
    actions=[]
    for i in range(h):
        logits=net(r.l.features(x,idx,torch.full_like(idx,h-i)))
        a=logits.masked_fill(~t[-2][idx],-torch.inf).argmax(1)
        actions.append(a)
        idx=t[-1][idx,a]
    seq=torch.stack(actions).numpy()
    summaries=[]
    for j,case in enumerate(c.astype('float64')):
        moves=np.broadcast_to(seq[:,j,None],(h,f.STATES))
        v,path=f.rollout(case,moves)
        full=np.broadcast_to(np.r_[seq[:,j],np.full(24,5)][:,None],(h+24,f.STATES))
        extended,tail=f.rollout(case,full)
        # Pessimistic stress: remove any beneficial effects earned in recovery.
        windfall=sum(max(case[5+p//25],0.) for _,_,p,_,_ in tail[h:] if 0<=p<100)
        summaries.append((v/case[0],extended/case[0],(extended-windfall)/case[0],
                          path[-1][3]!=-2,tail[-1][3]!=-2,tail[-1][3]==100))
    return np.array(summaries)


@torch.no_grad()
def study():
    torch.set_num_threads(1)
    spec=json.load(open('spec.json'))
    ck=torch.load('resume.pt',map_location='cpu',weights_only=True)
    m=torch.nn.Sequential(torch.nn.Linear(17,96),torch.nn.SiLU(),torch.nn.Linear(96,96),
                          torch.nn.SiLU(),torch.nn.Linear(96,6))
    report=dict(index=ck['index'],results=[])
    for h in (24,36,48):
        c=r.sample(spec,256,92107333+h)
        m.load_state_dict(load_file('seed.safetensors'))
        a=audit(m,c,h)
        m.load_state_dict(ck['candidate'])
        b=audit(m,c,h)
        delta=b[:,:3]-a[:,:3]
        report['results'].append(dict(h=h,n=len(c),mean=delta.mean(0).tolist(),
            wins=(delta>.001).sum(0).tolist(),losses=(delta<-.001).sum(0).tolist(),
            base_risk=a[:,3:].sum(0).tolist(),risk=b[:,3:].sum(0).tolist()))
    return report


if __name__=='__main__':
    print(json.dumps(study(),allow_nan=False))
