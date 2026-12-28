"""Terminal-reward group policy optimization inside a pinned Qwen3 language model."""
import os
import time
import json
import math
import sys
from pathlib import Path

import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
from safetensors.torch import load_file, save_file
from transformers import AutoModelForCausalLM, AutoTokenizer
if __package__:
    from . import tools32 as env
else:
    import tools32 as env
sim=env.sim
REV='cdbee75f17c01a7cc42f958dc650907174af0554'
RANK=8
TEMP=1.8


class Delta(nn.Module):
    def __init__(self,base):
        super().__init__()
        self.base=base
        self.A=nn.Parameter(torch.empty(RANK,base.in_features,device='cuda'))
        self.B=nn.Parameter(torch.zeros(base.out_features,RANK,device='cuda'))
        nn.init.kaiming_uniform_(self.A,a=math.sqrt(5))

    def forward(self,x):
        y=F.linear(F.linear(x,self.A.bfloat16()),self.B.bfloat16())
        return self.base(x)+y*2


class Agent:
    def __init__(self,bs):
        if Path('ready').read_text()!=REV or 'A100' not in torch.cuda.get_device_name():
            raise ValueError('Wrong weights or hardware')
        self.bs=bs
        self.tok=AutoTokenizer.from_pretrained('base',local_files_only=True,padding_side='left')
        self.model=AutoModelForCausalLM.from_pretrained('base',device_map={'':'cuda'},
            dtype=torch.bfloat16,attn_implementation='sdpa',local_files_only=True).eval()
        self.model.requires_grad_(False)
        self.body=self.model.model
        self.params={}
        for i,layer in enumerate(self.body.layers[-4:]):
            for k in ['q_proj','v_proj']:
                module=Delta(getattr(layer.self_attn,k))
                setattr(layer.self_attn,k,module)
                self.params[f'model.layers.{i+len(self.body.layers)-4}.self_attn.{k}.lora_A.weight']=module.A
                self.params[f'model.layers.{i+len(self.body.layers)-4}.self_attn.{k}.lora_B.weight']=module.B
        tokens=[self.tok.encode(ch,add_special_tokens=False) for ch in env.TOKENS]
        assert all(len(t)==1 for t in tokens)
        self.head=self.model.lm_head.weight[[t[0] for t in tokens]].float()
        self.opt=torch.optim.AdamW(list(self.params.values()),lr=.00012,fused=True)
        self.states=self.tokens=self.calls=0
        self.parity=None
        def cache(_,args,kwargs):
            self.hidden=args[0] if args else kwargs['hidden_states']
        self.body.layers[-4].register_forward_pre_hook(cache,with_kwargs=True)

    @torch.no_grad()
    def restore(self,path):
        state=load_file(str(path))
        if state.keys()!=self.params.keys():
            raise ValueError('Adapter keys')
        for k,p in self.params.items():
            p.copy_(state[k])

    def suffix(self,h):
        pos=torch.arange(h.shape[1],device=h.device)[None,:]
        pe=self.body.rotary_emb(h,pos)
        for layer in self.body.layers[-4:]:
            h=layer(h,position_embeddings=pe,attention_mask=None,position_ids=pos,use_cache=False)
            if isinstance(h,tuple):
                h=h[0]
        return F.linear(self.body.norm(h[:,-1]).float(),self.head)

    @torch.no_grad()
    def rollout(self,case,stochastic=True):
        s,tape,times=case
        data=[]
        history=[]
        self.calls+=len(s.alloy)*len(times)
        for i,tm in enumerate(times):
            v=sim.see(s,tape,i,tm)
            rows,inv=np.unique(env.observe(v),return_inverse=True)
            ids=self.tok([env.PREFIX+r for r in rows],add_special_tokens=False,return_tensors='pt')['input_ids']
            # Do not silently pad unequal token lengths: the cached suffix assumes causal attention.
            self.states+=len(rows)
            self.tokens+=ids.numel()
            zs=[]
            hs=[]
            for chunk in ids.split(self.bs):
                out=self.body(chunk.cuda(),use_cache=False).last_hidden_state
                z=F.linear(out[:,-1].float(),self.head)
                if self.parity is None:
                    self.parity=float((z-self.suffix(self.hidden)).abs().max())
                    if self.parity>.005:
                        raise ArithmeticError('Suffix mismatch')
                zs.append(z)
                if stochastic:
                    hs.append(self.hidden.detach())
            inv=torch.as_tensor(inv.ravel(),device='cuda')
            legal=torch.as_tensor(env.mask(v),device='cuda')
            logits=torch.cat(zs)[inv].masked_fill(~legal,-1e6)/TEMP
            if stochastic:
                logp=logits.log_softmax(-1)
                a=torch.multinomial(logp.exp(),1).squeeze(1)
                data.append((hs,inv,legal,a,logp))
            else:
                a=logits.argmax(1)
            act=a.cpu().numpy()
            history.append(act)
            s=env.dispatch(v,act,(times+(240,))[i+1]-tm,tape)
        return s,np.stack(history),data

    def optimize(self,data,reward,g,epochs=2):
        r=torch.tensor(reward,dtype=torch.float32,device='cuda').view(-1,g)
        sd=r.std(1,keepdim=True,unbiased=False)
        adv=((r-r.mean(1,keepdim=True))/sd.clamp_min(.05)).flatten()
        informative=int((sd>1e-6).sum())
        if not informative:
            return dict(groups=0,updates=0)
        # Each hidden state is stored once even when multiple trajectories visit it.
        bank=[]
        links=[]
        k=0
        for hs,inv,*_ in data:
            bank.extend(hs)
            links.append(inv+k)
            k+=sum(len(b) for b in hs)
        hidden=torch.cat(bank)
        key=torch.cat(links)
        legal,act,old=[torch.cat(col) for col in list(zip(*data))[2:]]
        adv=adv.repeat(len(data))
        valid=(adv.abs()>1e-6).nonzero().flatten()
        # Release references to individual chunks before backward.
        for hs,*_ in data:
            hs.clear()
        bank.clear()
        steps=0
        stats=[]
        for _ in range(epochs):
            perm=valid[torch.randperm(len(valid),device='cuda')]
            for batch in perm.split(self.bs*4):
                self.opt.zero_grad(set_to_none=True)
                for idx in batch.split(self.bs):
                    z=self.suffix(hidden[key[idx]])/TEMP
                    lp=z.masked_fill(~legal[idx],-1e6).log_softmax(-1)
                    a=act[idx,None]
                    ratio=(lp-old[idx]).gather(1,a).squeeze(1).exp()
                    gain=torch.minimum(ratio*adv[idx],ratio.clamp(.8,1.2)*adv[idx])
                    kl=(old[idx].exp()*(old[idx]-lp)).sum(1)
                    ent=-(lp.exp()*lp).sum(1)
                    loss=(-gain+.04*kl-.01*ent).sum()/len(batch)
                    loss.backward()
                    stats.append(torch.stack((kl.detach().mean(),ent.detach().mean())))
                norm=nn.utils.clip_grad_norm_(list(self.params.values()),1.,error_if_nonfinite=True)
                self.opt.step()
                steps+=1
        kl,ent=torch.stack(stats).mean(0).tolist()
        delta=sum((p**2).sum().detach() for k,p in self.params.items() if 'lora_B' in k).sqrt()
        return dict(groups=informative,updates=steps,kl=kl,entropy=ent,norm=float(norm),B_norm=float(delta))

    def checkpoint(self,index):
        file=Path('adapter.safetensors')
        save_file({k:p.detach().cpu().bfloat16() for k,p in self.params.items()},str(file.with_suffix('.tmp')),
                  metadata=dict(base=REV,index=str(index),rank=str(RANK),alpha=str(2*RANK)))
        file.with_suffix('.tmp').replace(file)
        torch.save(dict(index=index,params={k:p.detach() for k,p in self.params.items()},
                        opt=self.opt.state_dict(),rng=torch.cuda.get_rng_state()),'resume.tmp')
        os.replace('resume.tmp','resume.pt')


def save(name,obj):
    path=Path(name)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,allow_nan=False))
    tmp.replace(path)


def evaluate(a,fit,n,seed,hard,check=False):
    case=sim.prepare(fit,n,seed,hard)
    s,h,_=a.rollout(case,False)
    actual=sim.score(s)
    rules=env.grade(case)
    other=np.logical_or.reduce([sim.score(v) for v in rules.values()])
    result=dict(model=env.record(s),rules={k:env.record(v) for k,v in rules.items()},
        unique=int((actual&~other).sum()),missed=int((~actual&other).sum()))
    if check:
        paired,examples=env.ablate(case,h,actual)
        result.update(pair_essential=int((paired&~other).sum()),
            witnesses=[x for x in examples if not other[x['row']]][:4])
    return result,h,actual


def blind(a,f,index):
    # Selection-free audit: use a distinct tape per milestone and never train on its rollouts.
    result={}
    for domain,hard in [('fit',False),('test',True)]:
        seed=94000000+index*2+int(hard)
        n=192
        case=sim.prepare(f[domain],n,seed,hard)
        trained,h,won=evaluate(a,f[domain],n,seed,hard)
        cached={k:p.detach().clone() for k,p in a.params.items() if 'lora_B' in k}
        try:
            for k in cached:
                a.params[k].data.zero_()
            base,_,pre=evaluate(a,f[domain],n,seed,hard)
        finally:
            for k,tensor in cached.items():
                a.params[k].data.copy_(tensor)
        other=np.logical_or.reduce([sim.score(v) for v in env.grade(case).values()])
        new=won&~other&~pre
        paired,examples=env.ablate(case,h,won)
        result[domain]=dict(seed=seed,hard=hard,trained=trained,base=base['model'],
            gains=int((won&~pre).sum()),losses=int((~won&pre).sum()),
            unique=int(new.sum()),essential=int((paired&new).sum()),
            examples=[x for x in examples if new[x['row']]][:5])
        np.savez_compressed('blind-%d-%s.npz'%(index,domain),actions=h,base=pre,
                            trained=won,rule_union=other,pairs=paired)
    save('blind-%d.json'%index,result)
    return result


def run(deadline,bs,n,g,mode):
    import fcntl
    lock=open('train.lock','w')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    torch.manual_seed(32107)
    torch.set_num_threads(2)
    f=json.loads(Path('fit.json').read_bytes())
    a=Agent(bs)
    index=0
    if Path('resume.pt').exists():
        ck=torch.load('resume.pt',weights_only=True,map_location='cuda')
        index=ck['index']
        for k,p in a.params.items():
            p.data.copy_(ck['params'][k])
        a.opt.load_state_dict(ck['opt'])
        torch.cuda.set_rng_state(ck['rng'].cpu())
    if mode=='pilot' and not index:
        pre,_,_=evaluate(a,f['fit'],48,41021,False)
        save('before.json',pre)
    until=time.monotonic()+max(0,deadline-time.time())
    while time.monotonic()<until-90 and not Path('STOP').exists():
        index+=1
        start=time.monotonic()
        prior=(a.states,a.tokens,a.calls)
        hard=index%3==0
        case=env.repeat(sim.prepare(f['fit'],n,5300000+index,hard),g)
        s,acts,data=a.rollout(case)
        reward=sim.value(s)
        if not np.array_equal(reward,sim.value(env.replay(case,acts))):
            raise ArithmeticError('Replay mismatch')
        torch.cuda.synchronize()
        learned=time.monotonic()
        stat=a.optimize(data,reward,g)
        del data
        torch.cuda.synchronize()
        elapsed=time.monotonic()-start
        row=dict(index=index,hard=hard,episodes=n*g,calls=a.calls-prior[2],states=a.states-prior[0],
            tokens=a.tokens-prior[1],sample_seconds=learned-start,seconds=elapsed,
            success=env.record(s),rl=stat,parity=a.parity,
            peak_mib=torch.cuda.max_memory_allocated()//2**20,
            reserved_mib=torch.cuda.max_memory_reserved()//2**20)
        a.checkpoint(index)
        save('checkpoint.json',row)
        if index in (2,10,50) or index%100==0:
            row['blind']=blind(a,f,index)
        elif mode=='pilot' or index%10==0:
            val,_,_=evaluate(a,f['fit'],48 if mode=='pilot' else 128,41021,False)
            row['validation']=val
        if mode=='pilot':
            save_file({k:p.detach().cpu().bfloat16() for k,p in a.params.items()},'pilot.safetensors')
        save('latest.json',row)
        with open('history.jsonl','a') as out:
            out.write(json.dumps(row,allow_nan=False)+'\n')
        if mode=='pilot':
            return


if __name__=='__main__':
    try:
        run(float(sys.argv[1]),*map(int,sys.argv[2:5]),sys.argv[5])
    except torch.cuda.OutOfMemoryError:
        if int(sys.argv[2])<=96:
            raise
        os.execv(sys.executable,[sys.executable,'-B','-u',__file__,sys.argv[1],
                 str(max(96,int(sys.argv[2])//2)),str(max(24,int(sys.argv[3])//2)),*sys.argv[4:]])
