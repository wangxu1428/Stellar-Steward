"""Recovery after biased job counterfactuals. Never train on validation episodes."""
from pathlib import Path
import numpy as np
import torch
from safetensors.torch import save_file
if __package__:
    from .replay33 import Runner,sim,e,stack,save,BASE
else:
    from replay33 import Runner,sim,e,stack,save,BASE

ARMS=['frozen','small','one','anchored','balanced']
SEED=338400


def pick_rows(acts,delta):
    # Keep at most one action disagreement per trajectory. Include confirmations.
    rng=np.random.default_rng(339017)
    j=np.arange(delta.shape[1])
    k=(np.abs(delta)+rng.random(delta.shape)*1e-7).argmax(0)
    unique=k*len(j)+j
    unique=unique[np.abs(delta.ravel()[unique])>.001]
    labels=acts.ravel()^(delta.ravel()>0).astype(int)
    halves=[rng.permutation(unique[labels[unique]%2==x]) for x in [0,1]]
    m=min(map(len,halves))
    if m==0:
        raise ValueError('No diversity')
    return unique,np.concatenate([h[:m] for h in halves])


def update(a,method,h,mask,ref,acts,delta,success):
    a.restore(BASE)
    opt=torch.optim.AdamW(a.params.values(),lr=.000018,fused=True)
    rng=np.random.default_rng(334321)
    unique,balanced=pick_rows(acts,delta)
    idx={'small':np.flatnonzero(abs(delta.ravel())>.001),'one':unique,
         'anchored':unique,'balanced':balanced}[method]
    preserve=np.flatnonzero(np.tile(success,len(acts)))
    if not len(preserve):
        raise ValueError('No successful anchors')
    anchors=method in ('anchored','balanced')
    for _ in range(12):
        ix=rng.choice(idx,8,replace=len(idx)<8)
        if anchors:
            ix=np.r_[ix,rng.choice(preserve,4)]
        logits=a.suffix(h[ix].cuda()).masked_fill(~mask[ix].cuda(),-1e6)
        lp=logits.log_softmax(-1)
        origin=ref[ix].cuda().log_softmax(-1)
        chosen=torch.as_tensor(acts.ravel()[ix],device='cuda')
        win=chosen^torch.as_tensor(delta.ravel()[ix]>0,device='cuda').long()
        gap=(lp-origin).gather(1,win[:,None])-(lp-origin).gather(1,(win^1)[:,None])
        loss=-torch.nn.functional.logsigmoid(.4*gap[:8]).mean()
        if anchors:
            loss=loss+5*(origin[8:].exp()*(origin[8:]-lp[8:])).sum(1).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(list(a.params.values()),1.,error_if_nonfinite=True)
        opt.step()
    path='repair-'+method+'.safetensors'
    save_file({k:p.detach().bfloat16().cpu() for k,p in a.params.items()},path,
              metadata=dict(method=method,source='training-only',rank='8',alpha='16'))
    return path,dict(pool=len(idx),confirmed=int((delta.ravel()[idx]<0).sum()),anchor=anchors)


def main():
    import json,time
    start=time.monotonic()
    fit=json.loads(Path('fit.json').read_bytes())
    runner=Runner()
    case=stack([sim.prepare(fit['fit'],64,331101+k,bool(k)) for k in range(2)])
    failure=np.load('failures.npz',allow_pickle=False)
    acts,delta,success=[failure[k] for k in ('actions','delta','success')]
    s,t,ts=case
    texts=[]
    masks=[]
    for i,tm in enumerate(ts):
        v=sim.see(s,t,i,tm)
        texts.extend(e.observe(v))
        masks.append(e.mask(v))
        s=e.dispatch(v,acts[i],(ts+(240,))[i+1]-tm,t)
    np.testing.assert_array_equal(sim.score(s),success)
    h=runner.encode(texts)
    mask=torch.as_tensor(np.concatenate(masks))
    ref=runner.forward_many(h).masked_fill(~mask,-1e6)
    parity=float((ref.argmax(1).numpy()==acts.ravel()).mean())
    if parity<.99:
        raise ArithmeticError('Encoding drift')
    files=[BASE]
    r=dict(arms={},tests={},parity=parity)
    for method in ARMS[1:]:
        file,r['arms'][method]=update(runner,method,h,mask,ref,acts,delta,success)
        files.append(file)
    save('repair.json',r)
    del h,ref
    for hard,domain in enumerate(['fit','test']):
        seeds=[SEED+100*hard+k for k in range(3)]
        case=stack([sim.prepare(fit[domain],48,k,bool(hard)) for k in seeds])
        paths,_=runner.play(case,files)
        result={}
        flags={k:sim.score(v) for k,v in e.grade(case).items()}
        for j,name in enumerate(ARMS):
            s=e.replay(case,paths[:,j])
            result[name]=dict(e.record(s),forge=float((paths[:,j]%2).mean()))
            flags[name]=sim.score(s)
        np.savez_compressed('repair-'+domain+'.npz',paths=paths,**flags)
        r['tests'][domain]=dict(seeds=seeds,arms=result,
            passed={k:v.reshape(3,-1).sum(1).tolist() for k,v in flags.items()})
        r.update(seconds=time.monotonic()-start,peak_mib=torch.cuda.max_memory_allocated()//2**20)
        save('repair.json',r)


if __name__=='__main__':
    main()
