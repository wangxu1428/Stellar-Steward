"""Reload a synthetic rank-eight adapter. Execute only bounded simulation calls."""
import json
import argparse
from pathlib import Path
import time
import torch
import torch.nn.functional as F
from safetensors.torch import load_file
if __package__:
    from .language27 import PREFIX,open_model,prompt,LastLayer,now,ref
else:
    from language27 import PREFIX,open_model,prompt,LastLayer,now,ref


@torch.no_grad()
def load(path,adapter):
    tok,model=open_model(path)
    layer=LastLayer(model).cuda()
    layer.load_state_dict(load_file(str(adapter)))
    down=model.model.layers[-1].mlp.down_proj
    down.weight.copy_(down.weight.float()+layer.right.weight@layer.left.weight)
    return tok,model


def decide(state,predictions,limit=1):
    if not 1<=limit<=8:
        raise ValueError('Tool budget outside menu')
    best=None
    calls=[]
    for i in predictions[:limit]:
        a,r,short,spent=ref.execute(state,i)
        ok=not short and a>=state[-1] and r>=state[-2]
        value=(ok, -spent if ok else -max(0,state[-1]-a)-max(0,state[-2]-r)-short*100)
        calls.append(dict(token='ABCDEFGH'[i],operator=ref.NAMES[i],program=ref.ACTIONS[i],
                    alloys=a,science=r,short=short,investment=spent,verified=ok))
        if best is None or value>best[0]:
            best=value,calls[-1]
        if ok:
            break
    if not best:
        raise ValueError('Empty plan')
    return dict(attempts=calls,submitted=best[1])


@torch.no_grad()
def infer(tok,model,rows):
    batch=tok([PREFIX+prompt(x) for x in rows],return_tensors='pt',padding=True).to('cuda')
    y=model.model(**batch,use_cache=False).last_hidden_state[:,-1]
    return F.linear(y,model.lm_head.weight[49:57]).argsort(1,descending=True).tolist()


@torch.no_grad()
def kv_test(tok,model):
    # Reuse only the common instruction. Discard each empire's private suffix.
    prefix=tok(PREFIX,return_tensors='pt').input_ids.cuda()
    length=prefix.shape[1]
    inputs=[]
    for i in range(32):
        suffix=tok(prompt(ref.state(i+9001)),add_special_tokens=False,return_tensors='pt').input_ids.cuda()
        inputs.append(suffix)
    cache=model.model(input_ids=prefix,use_cache=True).past_key_values
    def compare(use_cache):
        scores=[]
        t=now()
        for x in inputs:
            if use_cache:
                cache.crop(length)
                y=model.model(input_ids=x,past_key_values=cache,use_cache=True)
                cache.crop(length)
            else:
                y=model.model(input_ids=torch.cat((prefix,x),1),use_cache=False)
            scores.append(F.linear(y.last_hidden_state[:,-1],model.lm_head.weight[49:57]))
        return torch.cat(scores),now()-t
    raw,t0=compare(False)
    fast,t1=compare(True)
    return dict(n=len(inputs),prefix=length,match=int((raw.argmax(1)==fast.argmax(1)).sum()),
                peak_delta=float((raw-fast).abs().max()),uncached_ms=1000*t0,cached_ms=1000*t1)


def replay(path,adapter):
    tok,model=load(path,adapter)
    start=now()
    predictions=[]
    for i in range(4096,8192,64):
        predictions.extend(infer(tok,model,[ref.state(j) for j in range(i,i+64)]))
    elapsed=now()-start
    proof=[]
    metrics={}
    for left,label in ((4096,'test'),(6144,'shift')):
        t=time.perf_counter()
        traces=[decide(ref.state(i),predictions[i-4096],2) for i in range(left,left+2048)]
        metrics[label]=dict(n=len(traces),first=sum(x['attempts'][0]['verified'] for x in traces),
                            two=sum(x['submitted']['verified'] for x in traces),
                            calls=sum(len(x['attempts']) for x in traces),
                            simulation_seconds=time.perf_counter()-t)
        for i,row in enumerate(traces,left):
            p=row['attempts'][0]
            proof.append([i,'ABCDEFGH'.index(p['token']),p['alloys'],p['science'],p['short'],p['investment']])
    return dict(metrics=metrics,elapsed=elapsed,persec=len(proof)/elapsed,kv=kv_test(tok,model)),proof


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('weights',type=Path)
    cli.add_argument('adapter',type=Path)
    cli.add_argument('--state',type=Path)
    cli.add_argument('--limit',type=int,default=1)
    args=cli.parse_args()
    if args.state:
        state=json.loads(args.state.read_text())
        if len(state)!=16 or not all(type(i) is int and 0<=i<=1000000 for i in state):
            raise ValueError('Expected 16 non-negative integers')
        tok,model=load(args.weights,args.adapter)
        print(json.dumps(decide(state,infer(tok,model,[state])[0],args.limit)))
    else:
        print(json.dumps(replay(args.weights,args.adapter)[0]))
