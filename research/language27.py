"""Offline masked tool calls with a real low-rank update of the last Llama MLP.

Run on one CUDA device with a pinned public snapshot, independent T2D labels
and an empty output directory. No network or model downloads from this module.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time
import numpy as np
import torch
import torch.nn.functional as F
from torch import nn
if __package__:
    from . import text27 as ref
else:
    import text27 as ref

REV='12fd25f77366fa6b3b4b768ec3050bf629380bac'
SHA='5af571cbf074e6d21a03528d2330792e532ca608f24ac70a143f6b369968ab8c'
PREFIX=('Plan four economic phases. Avoid shortages, meet alloy and research targets. '
        'Choose one tool. A adaptive B industry pivot C science pivot D forge E science '
        'F save late G research then save H local only. ')


def prompt(x):
    m,e,c,a,p,v,mi,ei,ci,base,size,start,d,ai,goal,res=x
    # Only information visible to the agent. War window is an announced exercise.
    return (f' Stock M{m} E{e} C{c} A{a}. Flow M{mi} E{ei} C{ci} A{ai} R{base}. '
            f'Work {p} slots {v:08b} size {size}. War {start} for {d}. '
            f'Need R{goal} A{res}. Extra R{goal-240*base} A{res-a-240*ai+12*d}. Tool:')


def now():
    torch.cuda.synchronize()
    return time.perf_counter()


def open_model(path):
    from transformers import AutoTokenizer,AutoModelForCausalLM
    if hashlib.sha256((path/'model.safetensors').read_bytes()).hexdigest()!=SHA:
        raise ValueError('Wrong weights')
    tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True,trust_remote_code=False)
    tokenizer.padding_side='left'
    model=AutoModelForCausalLM.from_pretrained(path,local_files_only=True,trust_remote_code=False,
                       use_safetensors=True,dtype=torch.bfloat16).cuda().eval().requires_grad_(False)
    if [tokenizer.encode(c,add_special_tokens=False) for c in 'ABCDEFGH']!=[[k] for k in range(49,57)]:
        raise ValueError('Tool token mismatch')
    return tokenizer,model


def capture(model,tok,rows,bs=64,render=prompt,prefix=PREFIX):
    """Cache last-token activation and residual, sufficient for a final down_proj update."""
    cache={}
    def hook(key):
        def read(_module,inputs):
            cache[key]=inputs[0][:,-1,:].detach().clone()
        return read
    down=model.model.layers[-1].mlp.down_proj
    hooks=[down.register_forward_pre_hook(hook('x')),model.model.norm.register_forward_pre_hook(hook('h'))]
    outputs=[]
    tokens=0
    try:
        start=now()
        for j in range(0,len(rows),bs):
            batch=tok([prefix+render(x) for x in rows[j:j+bs]],return_tensors='pt',padding=True).to('cuda')
            tokens+=batch.input_ids.numel()
            with torch.no_grad():
                y=model.model(**batch,use_cache=False).last_hidden_state[:,-1]
            outputs.append((cache['x'],cache['h'],F.linear(y,model.lm_head.weight[49:57]).float()))
        elapsed=now()-start
    finally:
        for h in hooks:
            h.remove()
    arrays=[torch.cat(x) for x in zip(*outputs)]
    return arrays,dict(seconds=elapsed,padded_tokens=tokens,tokens_s=tokens/elapsed,states_s=len(rows)/elapsed)


class LastLayer(nn.Module):
    def __init__(self,model,rank=8):
        super().__init__()
        d=model.model.layers[-1].mlp.down_proj
        self.left=nn.Linear(d.in_features,rank,bias=False)
        self.right=nn.Linear(rank,d.out_features,bias=False)
        nn.init.zeros_(self.right.weight)
        self.register_buffer('norm',model.model.norm.weight.float().detach(),persistent=False)
        self.register_buffer('head',model.lm_head.weight[49:57].float().detach(),persistent=False)
        self.eps=model.config.rms_norm_eps

    def forward(self,x,h):
        z=h.float()+self.right(self.left(x.float()))
        z=z*torch.rsqrt(z.square().mean(1,keepdim=True)+self.eps)
        return F.linear(z*self.norm,self.head)


def fit(adapter,x,h,wins,teacher,phase,steps,seed):
    start=now()
    batch=256
    opt=torch.optim.AdamW(adapter.parameters(),lr=.0015,weight_decay=.001)
    gen=torch.Generator(device='cuda').manual_seed(seed)
    for _ in range(steps):
        idx=torch.randint(4096,(batch,),generator=gen,device='cuda')
        logits=adapter(x[idx],h[idx])
        if phase=='sft':
            loss=F.cross_entropy(logits,teacher[idx])
        else:
            reward=wins[idx]
            logp=logits.log_softmax(1)
            # Equal-budget full-information policy gradient. A paired preference
            # loss compares all successful and unsuccessful operators per state.
            advantage=reward-reward.mean(1,keepdim=True)
            pairs=reward[:,:,None]*(1-reward[:,None,:])
            margin=logits[:,:,None]-logits[:,None,:]
            pref=-(F.logsigmoid(margin)*pairs).sum()/pairs.sum().clamp_min(1)
            loss=-(logp.exp()*advantage).sum(1).mean()+.35*pref-.05*logp.mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(adapter.parameters(),1.)
        opt.step()
    seconds=now()-start
    return dict(steps=steps,seconds=seconds,samples_s=batch*steps/seconds,loss=float(loss.detach()))


def stats(z,wins):
    table={}
    for name,sl in [('train',slice(0,4096)),('test',slice(4096,6144)),('shift',slice(6144,8192))]:
        y=wins[sl]
        order=z[sl].argsort(1,descending=True)
        ok=y.gather(1,order)
        table[name]=dict(n=len(y),success=int(ok[:,0].sum()),possible=int(y.amax(1).sum()),
                         first_two=int(ok[:,:2].amax(1).sum()),calls_two=int(2*len(y)-ok[:,0].sum()),
                         histogram=torch.bincount(order[:,0],minlength=8).tolist())
    return table


def run(path,labels,out):
    from safetensors.torch import save_file
    torch.manual_seed(27001)
    tok,model=open_model(path)
    data=json.loads(labels.read_text())
    bits=bytes.fromhex(data['labels'])
    if len(bits)!=8192 or hashlib.sha256(bits).hexdigest()!=data['sha']:
        raise ValueError('Missing CPU verifier labels')
    states=[ref.state(i) for i in range(len(bits))]
    teacher=torch.tensor([1 if x[11]<90 or x[3]<100 or x[8]<4 else 2 for x in states],device='cuda')
    wins=torch.tensor(np.unpackbits(np.frombuffer(bits,np.uint8)[:,None],axis=1,bitorder='little'),
                      device='cuda',dtype=torch.float)
    capture(model,tok,states[:16])
    (x,h,raw),speed=capture(model,tok,states)
    adapter=LastLayer(model).cuda()
    result=dict(device=torch.cuda.get_device_name(),model='SmolLM2-135M-Instruct',revision=REV,
                total=sum(p.numel() for p in model.parameters()),trained=sum(p.numel() for p in adapter.parameters()),
                cache_bytes=x.nbytes+h.nbytes,capture=speed,labels=data['sha'],base=stats(raw,wins),
                heuristic=stats(F.one_hot(teacher,8).float(),wins),
                adaptive=stats(F.one_hot(torch.zeros_like(teacher),8).float(),wins))
    for phase,steps in [('sft',180),('reward',520)]:
        result[phase+'_fit']=fit(adapter,x,h,wins,teacher,phase,steps,27002+steps)
        with torch.no_grad():
            z=adapter(x,h)
            result[phase]=stats(z,wins)
    out.mkdir(exist_ok=False)
    save_file(adapter.state_dict(),str(out/'adapter.safetensors'))
    with torch.no_grad():
        down=model.model.layers[-1].mlp.down_proj
        down.weight.copy_(down.weight.float()+adapter.right.weight@adapter.left.weight)
        (_,_,merged),speed=capture(model,tok,states[4096:])
        result['merged_speed']=speed
        result['agreement']=int((merged.argmax(1)==z[4096:].argmax(1)).sum())
        full=torch.cat((z[:4096],merged))
        result['merged']=stats(full,wins)
        chosen=merged.argmax(1).tolist()
    # Independent direct settlement of selected tools, with no label lookup for the action.
    receipt=[]
    for j,idx in enumerate(chosen):
        x0=states[j+4096]
        a,r,missing,spent=ref.execute(x0,idx)
        success=a>=x0[-1] and r>=x0[-2] and not missing
        if success!=bool(bits[j+4096]&(1<<idx)):
            raise ArithmeticError('Verifier mismatch')
        receipt.append((j+4096,idx,a,r,missing,spent))
    (out/'decisions.json').write_text(json.dumps(receipt))
    result['verified']=len(receipt)
    result['peak_mib']=torch.cuda.max_memory_allocated()/2**20
    result['examples']=receipt[:3]
    (out/'metrics.json').write_text(json.dumps(result,allow_nan=False))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('path','labels','out'):
        p.add_argument(name,type=Path)
    print(json.dumps(run(**vars(p.parse_args())),allow_nan=False))
