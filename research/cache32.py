"""Fixed-adapter side experiment. Stream frozen blocks inside a small GPU budget."""
import json
from pathlib import Path
import time
import torch
import torch.nn.functional as F
import numpy as np
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import load_file
if __package__:
    from . import tools32 as e
    from .galaxy32 import Delta
else:
    import tools32 as e
    from galaxy32 import Delta


def shared_prefix(ids):
    columns=(ids==ids[:1]).all(0)
    return int(columns.long().cumprod(0).sum())


def quantize(x,bits):
    limit=2**(bits-1)-1
    scale=x.float().abs().amax(-1,keepdim=True).clamp_min(1e-8)/limit
    q=(x.float()/scale).round().clamp(-limit,limit).to(torch.int8)
    if bits==4:
        v=(q+8).to(torch.uint8)
        q=v[...,::2]|(v[...,1::2]<<4)
        unpack=torch.stack((q&15,q>>4),-1).flatten(-2).to(torch.int8)-8
    else:
        unpack=q
    return (unpack.float()*scale).bfloat16(),q.numel()+4*scale.numel()


@torch.no_grad()
def run():
    torch.set_num_threads(2)
    if torch.cuda.mem_get_info()[0]<4200*2**20:
        raise RuntimeError('Insufficient spare memory')
    torch.cuda.set_per_process_memory_fraction(.063)
    m=AutoModelForCausalLM.from_pretrained('base',device_map={'':'cpu'},dtype=torch.bfloat16,
              local_files_only=True,attn_implementation='sdpa').eval()
    tok=AutoTokenizer.from_pretrained('base',local_files_only=True)
    file=Path('pilot.safetensors')
    state=load_file(str(file))
    fit=json.loads(Path('fit.json').read_bytes())['fit']
    s,tape,times=e.sim.prepare(fit,48,395120,True)
    prompts=[]
    legal=[]
    for i,tm in enumerate(times):
        v=e.sim.see(s,tape,i,tm)
        prompts+=e.observe(v)
        legal.append(e.mask(v))
        s=e.sim.advance(v,e.sim.balance(v),(times+(240,))[i+1]-tm,tape)
    legal=torch.as_tensor(np.concatenate(legal))
    ids=tok([e.PREFIX+r for r in prompts],add_special_tokens=False,return_tensors='pt')['input_ids']
    prefix=shared_prefix(ids)
    head=m.lm_head.weight[[tok.encode(ch,add_special_tokens=False)[0] for ch in e.TOKENS]].float().cuda()
    net=m.model
    h=net.embed_tokens(ids)
    pos=torch.arange(h.shape[1],device='cuda')[None,:]
    pe=net.rotary_emb.cuda()(h[:1].cuda(),pos)
    def layer_call(layer,x):
        return layer(x,position_embeddings=pe,attention_mask=None,position_ids=pos,use_cache=False)
    def forward(layer,x):
        layer.cuda()
        result=torch.cat([layer_call(layer,chunk.cuda()).cpu() for chunk in x.split(24)])
        layer.cpu()
        return result
    for layer in net.layers[:-4]:
        h=forward(layer,h)
    for i,layer in enumerate(net.layers[-4:]):
        for k in ['q_proj','v_proj']:
            obj=Delta(getattr(layer.self_attn,k))
            for key in ('A','B'):
                getattr(obj,key).copy_(state[f'model.layers.{i+len(net.layers)-4}.self_attn.{k}.lora_{key}.weight'])
            setattr(layer.self_attn,k,obj)
        layer.cuda()
    net.norm.cuda()
    def score(x):
        for layer in net.layers[-4:]:
            x=layer_call(layer,x)
        return F.linear(net.norm(x[:,-1]).float(),head)
    # Check values in addition to tokens before sharing a prefix.
    if not torch.equal(h[:,:prefix],h[:1,:prefix].expand(len(h),-1,-1)):
        raise ArithmeticError('Hidden prefix mismatch')
    reference=None
    report={}
    for mode in ['bf16','shared','int8','shared8','shared4']:
        outputs=[]
        bytes_=0
        shared=mode.startswith('shared')
        if shared:
            cached=h[:1,:prefix].cuda()
            bytes_+=cached.numel()*2
        for raw in h.split(24):
            suffix=raw[:,prefix:] if shared else raw
            x=suffix.cuda()
            if mode in ['shared4','shared8','int8']:
                x,size=quantize(x,4 if mode=='shared4' else 8)
            else:
                size=x.numel()*2
            bytes_+=size
            if shared:
                x=torch.cat((cached.expand(len(x),-1,-1),x),1)
            outputs.append(score(x).cpu())
        out=torch.cat(outputs)
        valid=out.masked_fill(~legal,-1e6)
        if reference is None:
            reference=valid
        diff=valid.argmax(1)!=reference.argmax(1)
        report[mode]=dict(bytes=bytes_,changed=int(diff.sum()),max_logit_error=float((valid-reference).abs().max()),
            illegal_before_mask=int((~legal[torch.arange(len(h)),out.argmax(1)]).sum()),
            illegal_after_mask=int((~legal[torch.arange(len(h)),valid.argmax(1)]).sum()))
    return dict(n=len(h),tokens=ids.shape[1],prefix=prefix,peak_mib=torch.cuda.max_memory_allocated()//2**20,
                results=report)


if __name__=='__main__':
    Path('cache-audit.json').write_text(json.dumps(run(),allow_nan=False))
