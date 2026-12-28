"""Isolated, fixed-start Qwen preference experiments on failed simulated rollouts."""
import gc
import json
import os
from pathlib import Path
import time
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
from safetensors.torch import load_file,save_file
from transformers import AutoModelForCausalLM,AutoTokenizer
if __package__:
    from . import tools32 as e
    from .galaxy32 import Agent,Delta,save
else:
    import tools32 as e
    from galaxy32 import Agent,Delta,save
sim=e.sim
BASE='milestone10'
ARMS=['frozen','sft','dpo','orpo','soft','hard','mixed']


def stack(cases):
    s,t,ts=zip(*cases)
    assert all(x==ts[0] for x in ts)
    return sim.State(*(np.concatenate(a) for a in zip(*s))),sim.Tape(
        np.concatenate([x.menus for x in t],1),
        *(np.concatenate(a) for a in list(zip(*t))[1:])),ts[0]


class Runner(Agent):
    def __init__(self):
        torch.set_num_threads(2)
        torch.manual_seed(33)
        torch.cuda.set_per_process_memory_fraction(.077)
        if torch.cuda.mem_get_info()[0]<4500*2**20:
            raise RuntimeError('Not enough spare memory')
        self.tok=AutoTokenizer.from_pretrained('base',local_files_only=True)
        self.model=AutoModelForCausalLM.from_pretrained('base',device_map={'':'cpu'},
            dtype=torch.bfloat16,attn_implementation='sdpa',local_files_only=True).eval()
        self.model.requires_grad_(False)
        self.body=self.model.model
        self.params={}
        for i,layer in enumerate(self.body.layers[-4:]):
            for k in ['q_proj','v_proj']:
                module=Delta(getattr(layer.self_attn,k))
                setattr(layer.self_attn,k,module)
                for param in ('A','B'):
                    name=f'model.layers.{i+len(self.body.layers)-4}.self_attn.{k}.lora_{param}.weight'
                    self.params[name]=getattr(module,param)
            layer.cuda()
        self.body.norm.cuda()
        self.body.rotary_emb.cuda()
        self.head=self.model.lm_head.weight[[self.tok.encode(ch,add_special_tokens=False)[0] for ch in e.TOKENS]].float().cuda()
        self.restore(BASE)
        self.audit=[]

    @torch.no_grad()
    def encode(self,rows):
        ids=self.tok([e.PREFIX+x for x in rows],add_special_tokens=False,return_tensors='pt')['input_ids']
        h=self.body.embed_tokens(ids)
        pos=torch.arange(h.shape[1],device='cuda')[None,:]
        pe=self.body.rotary_emb(h[:1].cuda(),pos)
        for layer in self.body.layers[:-4]:
            layer.cuda()
            h=torch.cat([layer(x.cuda(),position_embeddings=pe,attention_mask=None,position_ids=pos,
                        use_cache=False).cpu() for x in h.split(20)])
            layer.cpu()
        return h

    @torch.no_grad()
    def forward_many(self,hidden,bs=16):
        return torch.cat([self.suffix(x.cuda()).cpu() for x in hidden.split(bs)])

    @torch.no_grad()
    def play(self,case,files,collect=False):
        count=len(files)
        s,t,ts=stack([case]*count)
        n=len(case[0].alloy)
        hist=[]
        data=[]
        for i,tm in enumerate(ts):
            v=sim.see(s,t,i,tm)
            strings,inv=np.unique(e.observe(v),return_inverse=True)
            hidden=self.encode(strings)
            legal=torch.as_tensor(e.mask(v))
            outputs=[]
            for j,file in enumerate(files):
                self.restore(file)
                sl=slice(j*n,(j+1)*n)
                outputs.append(self.forward_many(hidden[inv.ravel()[sl]]))
            z=torch.cat(outputs).masked_fill(~legal,-1e6)
            act=z.argmax(1).numpy()
            if collect:
                data.append((hidden[inv.ravel()],legal,z))
            hist.append(act)
            s=e.dispatch(v,act,(ts+(240,))[i+1]-tm,t)
        return np.stack(hist).reshape(len(ts),count,n),data

    def update(self,method,bank,delta,acts):
        self.restore(BASE)
        opt=torch.optim.AdamW(self.params.values(),lr=.00018,fused=True)
        rng=np.random.default_rng(33030)
        candidates=np.flatnonzero(abs(delta)>.001)
        if not len(candidates):
            raise ValueError('No informative failed states')
        order=candidates[np.argsort(-np.abs(delta[candidates]))]
        ids=order[:min(160,len(order))] if method=='hard' else candidates
        objective=[]
        hidden,valid,z0=bank
        # One supervised contrast changes the job but holds the technology fixed.
        for step in range(32):
            ix=rng.choice(ids,8,replace=len(ids)<8)
            x=hidden[ix].cuda()
            legal=valid[ix].cuda()
            chosen=torch.as_tensor(acts[ix],device='cuda')
            diff=torch.as_tensor(delta[ix],device='cuda',dtype=torch.float32)
            win=chosen^(diff>0).long()
            lose=win^1
            opt.zero_grad(set_to_none=True)
            logp=self.suffix(x).masked_fill(~legal,-1e6).log_softmax(-1)
            ref=z0[ix].cuda().log_softmax(-1)
            def pick(p,y):
                return p.gather(1,y[:,None]).squeeze(1)
            yes,no=pick(logp,win),pick(logp,lose)
            gap=yes-no
            rel=gap-(pick(ref,win)-pick(ref,lose))
            if method=='sft':
                loss=-yes
            elif method=='orpo':
                def odds(y):
                    return y-torch.log1p(-y.exp().clamp_max(.999999))
                loss=-yes-.2*F.logsigmoid(odds(yes)-odds(no))
            elif method=='soft':
                loss=F.binary_cross_entropy_with_logits(gap,torch.sigmoid(diff.abs()*3),reduction='none')
            elif method=='mixed':
                loss=-F.logsigmoid(.4*rel)-.2*yes+.03*(ref.exp()*(ref-logp)).sum(1)
            elif method in ('hard','dpo'):
                loss=-F.logsigmoid(.4*rel)
            else:
                raise ValueError(method)
            loss.mean().backward()
            nn.utils.clip_grad_norm_(list(self.params.values()),1.,error_if_nonfinite=True)
            opt.step()
            objective.append(float(loss.detach().mean()))
        dest='alt-'+method+'.safetensors'
        save_file({k:p.detach().bfloat16().cpu() for k,p in self.params.items()},dest,
                  metadata={'method':method,'source':'simulated-failure','rank':'8','alpha':'16'})
        return dest,dict(loss=float(np.mean(objective)),pool=len(ids),samples=256)


def labels(case,h,actual):
    # No teacher policy or future state is passed to the LM. Branches are offline labels.
    vals=[]
    for i in range(len(h)):
        other=h.copy()
        other[i]^=1
        vals.append(sim.value(e.replay(case,other))-sim.value(actual))
    return np.stack(vals)*(~sim.score(actual))[None,:]


def run():
    start=time.monotonic()
    fit=json.loads(Path('fit.json').read_bytes())
    agent=Runner()
    training=stack([sim.prepare(fit['fit'],64,331101+k,bool(k)) for k in range(2)])
    path,rows=agent.play(training,[BASE],True)
    acts=path[:,0]
    actual=e.replay(training,acts)
    y=labels(training,acts,actual)
    bank=[torch.cat(v) for v in zip(*rows)]
    del rows
    gc.collect()
    report=dict(training=e.record(actual),changed=int((np.abs(y)>.001).sum()),
                improvable=int((y>.001).sum()),positive_games=int((y.max(0)>.001).sum()),arms={},tests={})
    np.savez_compressed('failures.npz',actions=acts,delta=y,success=sim.score(actual))
    save('side.json',report)
    files=[BASE]
    for name in ARMS[1:]:
        f,stat=agent.update(name,bank,y.ravel(),acts.ravel())
        files.append(f)
        report['arms'][name]=stat
        save('side.json',report)
    del bank
    gc.collect()
    for hard,domain in enumerate(['fit','test']):
        # Per-domain three predeclared blind sets, disjoint from training and live monitoring.
        seeds=[335000+hard*100+i for i in range(3)]
        case=stack([sim.prepare(fit[domain],48,k,bool(hard)) for k in seeds])
        trajectories,_=agent.play(case,files)
        scores={k:sim.score(v) for k,v in e.grade(case).items()}
        result={}
        for j,name in enumerate(ARMS):
            s=e.replay(case,trajectories[:,j])
            result[name]=e.record(s)
            scores[name]=sim.score(s)
        np.savez_compressed('audit-'+domain+'.npz',paths=trajectories,**scores)
        report['tests'][domain]=dict(seeds=seeds,arms=result,passed={k:v.reshape(3,-1).sum(1).tolist() for k,v in scores.items()})
        report['seconds']=time.monotonic()-start
        report['peak_mib']=torch.cuda.max_memory_allocated()//2**20
        save('side.json',report)
    save('complete.json',report)


if __name__=='__main__':
    run()
