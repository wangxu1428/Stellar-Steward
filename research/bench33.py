"""Ablate one decoder or scheduling decision at a time on identical frozen states."""
import json
from pathlib import Path
import time
import numpy as np
import torch
from torch.nn.attention import SDPBackend,sdpa_kernel
import torch.nn.functional as F
if __package__:
    from .replay33 import Runner,e,sim,save
else:
    from replay33 import Runner,e,sim,save


@torch.no_grad()
def main():
    model=Runner()
    fit=json.loads(Path('fit.json').read_bytes())['fit']
    s,t,ts=sim.prepare(fit,48,337100,True)
    strings=[]
    legal=[]
    draft=[]
    for i,tm in enumerate(ts):
        v=sim.see(s,t,i,tm)
        strings.extend(e.observe(v))
        legal.append(e.mask(v))
        a=sim.balance(v)
        draft.append(2*np.searchsorted(e.BITS,sim.pick(v,a))+a%2)
        s=sim.advance(v,a,(ts+(240,))[i+1]-tm,t)
    hidden=model.encode(strings)
    valid=torch.as_tensor(np.concatenate(legal))
    n=len(strings)
    reference=model.forward_many(hidden)
    ref=reference.masked_fill(~valid,-1e6).argmax(1)
    output=dict(n=n,duplicate=n-len(set(strings)),runs={})
    def record(key,z):
        z=z.masked_fill(~valid,-1e6)
        output['runs'][key]=dict(flips=int((z.argmax(1)!=ref).sum()),
            max_error=float((z-reference.masked_fill(~valid,-1e6)).abs().max()))
    def check(key,fn,bs=16):
        times=[]
        for _ in range(3):
            torch.cuda.synchronize()
            t0=time.perf_counter()
            z=torch.cat([fn(x.cuda()).cpu() for x in hidden.split(bs)])
            torch.cuda.synchronize()
            times.append(time.perf_counter()-t0)
        record(key,z)
        output['runs'][key]['median_ms']=round(float(np.median(times))*1000,3)
        save('inference.json',output)
    for b in [16,8,32,4,24]:
        check('batch'+str(b),model.suffix,b)
    for k,backend in [('flash',SDPBackend.FLASH_ATTENTION),('math',SDPBackend.MATH),('efficient',SDPBackend.EFFICIENT_ATTENTION)]:
        try:
            with sdpa_kernel(backend):
                check(k,model.suffix)
        except RuntimeError as ex:
            output['runs'][k]=dict(unsupported=str(ex)[:160])
    def partial(x,depth=4,window=0):
        p=torch.arange(x.shape[1],device='cuda')[None,:]
        pe=model.body.rotary_emb(x,p)
        mask=None
        if window:
            dist=p.T-p
            mask=((dist>=0)&(dist<window))[None,None,:,:]
        for layer in model.body.layers[-4:][:depth]:
            x=layer(x,position_embeddings=pe,attention_mask=mask,position_ids=p,use_cache=False)
        return F.linear(model.body.norm(x[:,-1]).float(),model.head)
    for depth in range(4):
        check('draft'+str(depth),lambda x:partial(x,depth))
    for w in (32,64,96,132):
        check('window'+str(w),lambda x:partial(x,window=w))
    for bits in [8,4]:
        for group in ['last','first','all']:
            original={}
            for i,layer in enumerate(model.body.layers[-4:]):
                if group=='last' and i!=3 or group=='first' and i!=0:
                    continue
                for w in [layer.self_attn.q_proj.base.weight,layer.self_attn.v_proj.base.weight]:
                    original[w]=w.clone()
                    scale=w.float().abs().amax(1,keepdim=True).clamp_min(1e-9)/(2**(bits-1)-1)
                    w.copy_((w.float()/scale).round()*scale)
            try:
                record('fake_QV_'+str(bits)+'_'+group,model.forward_many(hidden))
            finally:
                for w,b in original.items():
                    w.copy_(b)
    # Fixed-view diagnostics. Altering a choice here is not a new episode.
    prev=torch.cat((ref[:48],ref[:-48]))
    for coefficient in [.5,1.,2.]:
        z=reference.clone()
        z[torch.arange(48,n),prev[48:]]-=coefficient
        record('previous_penalty'+str(coefficient),z)
    match=prev==ref
    output['draft_rule_equal']=int((torch.tensor(np.concatenate(draft))==ref).sum())
    output['draft_previous_equal']=int(match[48:].sum())
    output['previous_n']=n-48
    output['peak_mib']=torch.cuda.max_memory_allocated()//2**20
    output['done']=True
    save('inference.json',output)


if __name__=='__main__':
    main()
