"""Single feedback round on failed plans. Each retry costs one more rollout."""
import json
import argparse
from pathlib import Path
import hashlib
import torch
from safetensors.torch import save_file
if __package__:
    from .language27 import capture,open_model,LastLayer,prompt,ref,now
    from .deploy27 import load,infer,decide
else:
    from language27 import capture,open_model,LastLayer,prompt,ref,now
    from deploy27 import load,infer,decide


def assess(x,action):
    a,r,miss,cost=ref.execute(x,action)
    deficits=max(x[-1]-a,0),max(x[-2]-r,0),miss
    return not any(deficits),deficits,cost


def category(deficits):
    a,r,miss=deficits
    if miss:
        return 'survival'
    if a and r:
        return 'both'
    return 'alloys' if a else 'science'


def feedback(row):
    x,i,(a,r,miss)=row
    focus=category(row[2])
    return (prompt(x)+f' {"ABCDEFGH"[i]} failed. Short A{a} R{r} deficit months {miss}. '
            f'Try a different tool. Priority {focus}')


def examples(labels):
    data=json.loads(labels.read_text())
    bits=bytes.fromhex(data['labels'])
    if len(bits)!=8192 or hashlib.sha256(bits).hexdigest()!=data['sha']:
        raise ValueError('Incorrect simulation labels')
    # Only examples on which the first action failed AND another action succeeds.
    train=[i for i,b in enumerate(bits[:4096]) if not b&1 and b]
    train_rows=[(ref.state(i),0,assess(ref.state(i),0)[1]) for i in train]
    return train_rows,[[(bits[i]>>a)&1 for a in range(8)] for i in train]


def alternatives(tok,retry,errors):
    if not errors:
        return []
    (_,_,second),_=capture(retry,tok,errors,render=feedback)
    second[torch.arange(len(errors)),torch.tensor([e[1] for e in errors])]=-torch.inf
    return second.argmax(1).tolist()


def study(path,labels,first,out):
    torch.manual_seed(27003)
    train_rows,targets=examples(labels)
    targets=torch.tensor(targets,device='cuda',dtype=torch.float)
    tok,model=open_model(path)
    (x,h,_),speed=capture(model,tok,train_rows,render=feedback)
    adapter=LastLayer(model).cuda()
    opt=torch.optim.AdamW(adapter.parameters(),lr=.001,fused=True)
    start=now()
    for _ in range(350):
        z=adapter(x,h)
        loss=-(z.log_softmax(1)*(targets/targets.sum(1,keepdim=True))).sum(1).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(adapter.parameters(),1.0)
        opt.step()
    elapsed=now()-start
    out.mkdir(exist_ok=False)
    save_file(adapter.state_dict(),str(out/'retry.safetensors'))
    del adapter,opt,model
    tok,policy=load(path,first)
    _,retry=load(path,out/'retry.safetensors')
    metrics=dict(examples=len(train_rows),capture=speed,train_s=elapsed,loss=float(loss.detach()))
    for hard in (False,True):
        # Fresh holdout, no overlap with the first experiment or the T2D labels.
        states=[ref.state(18071+int(hard)*2000+i,hard=hard) for i in range(1024)]
        start=now()
        order=[]
        for j in range(0,len(states),64):
            order.extend(infer(tok,policy,states[j:j+64]))
        first_stage=now()-start
        results=[assess(state,row[0]) for state,row in zip(states,order,strict=True)]
        failures=[i for i,x in enumerate(results) if not x[0]]
        when=now()
        errors=[(states[i],order[i][0],results[i][1]) for i in failures]
        selected=alternatives(tok,retry,errors)
        recovered=sum(assess(states[i],k)[0] for i,k in zip(failures,selected,strict=True))
        extra=now()-when
        # Frozen comparison: the most frequent successful backup on training failures.
        standard=int(targets.sum(0).argmax())
        table=[[int(assess(x,a)[0]) for a in range(8)] for x in states]
        fixed=sum(any((r[0],r[standard])) for r in table)
        base=sum(r[0] for r in table)
        m=dict(n=len(states),single=len(states)-len(failures),adaptive=base,fixed=fixed,
               fixed_operator=standard,verified=len(states)-len(failures)+recovered,
               histogram=[selected.count(i) for i in range(8)],possible=sum(map(any,table)),
               calls=len(states)+len(failures),first_s=first_stage,extra_s=extra,
               first_actions=[sum(row[0]==i for row in order) for i in range(8)])
        metrics['shift' if hard else 'test']=m
    return metrics


def react(tok,policy,retry,state):
    primary=infer(tok,policy,[state])[0][0]
    ok,gap,_=assess(state,primary)
    orders=[primary]
    if not ok:
        orders+=alternatives(tok,retry,[(state,primary,gap)])
    return dict(state=state,**decide(state,orders,2))


def benchmark(path,first,second,labels):
    # Both comparators are frozen using only recoverable training failures.
    train,targets=examples(labels)
    def winner(group):
        return max(range(1,8),key=lambda i:sum(t[i] for t in group))
    fixed=winner(targets)
    groups={}
    for row,t in zip(train,targets,strict=True):
        groups.setdefault(category(row[2]),[]).append(t)
    rules={k:winner(v) for k,v in groups.items()}
    tok,policy=load(path,first)
    _,retry=load(path,second)
    result=dict(rules=rules,fixed=fixed)
    for hard in (False,True):
        states=[ref.state(30111+int(hard)*5000+i,hard=hard) for i in range(2048)]
        start=now()
        primary=[r[0] for j in range(0,len(states),64) for r in infer(tok,policy,states[j:j+64])]
        if any(primary):
            raise ValueError('Comparators require a shared A opening')
        errors=[]
        for x in states:
            ok,gap,_=assess(x,0)
            if not ok:
                errors.append((x,0,gap))
        t1=now()
        selected=alternatives(tok,retry,errors)
        t2=now()
        learned=[assess(e[0],a)[0] for e,a in zip(errors,selected,strict=True)]
        t3=now()
        rule=[assess(x,rules.get(category(gap),fixed))[0] for x,_,gap in errors]
        t4=now()
        const=[assess(x,fixed)[0] for x,_,_ in errors]
        primary_ok=len(states)-len(errors)
        result['shift' if hard else 'test']=dict(n=len(states),first=primary_ok,
            verified=primary_ok+sum(learned),fixed=primary_ok+sum(const),rule=primary_ok+sum(rule),
            model_only=sum(a and not b for a,b in zip(learned,rule,strict=True)),
            rule_only=sum(b and not a for a,b in zip(learned,rule,strict=True)),
            calls=len(states)+len(errors),histogram=[selected.count(a) for a in range(8)],
            opening_s=t1-start,retry_forward_s=t2-t1,retry_total_s=t3-t1,rule_retry_s=t4-t3)
        if not hard and any(learned):
            x=errors[learned.index(True)][0]
            result['example']=react(tok,policy,retry,x)
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('mode',choices=('train','play','benchmark'))
    for name in ('weights','first','second'):
        cli.add_argument(name,type=Path)
    cli.add_argument('--labels',type=Path)
    cli.add_argument('--seed',type=int,default=18071)
    cli.add_argument('--hard',action='store_true')
    cli.add_argument('--state',type=Path)
    args=cli.parse_args()
    if args.mode=='play':
        state=json.loads(args.state.read_text()) if args.state else ref.state(args.seed,hard=args.hard)
        if not isinstance(state,(list,tuple)) or len(state)!=16 or not all(
                type(i) is int and 0<=i<=1000000 for i in state) or state[5]>255:
            cli.error('Expected 16 bounded non-negative integers, vacancies must fit eight bits')
        tok,policy=load(args.weights,args.first)
        _,retry=load(args.weights,args.second)
        result=react(tok,policy,retry,state)
    elif not args.labels:
        cli.error('Supply --labels for training and benchmarks')
    elif args.mode=='train':
        result=study(args.weights,args.labels,args.first,args.second)
    else:
        result=benchmark(args.weights,args.first,args.second,args.labels)
    print(json.dumps(result,allow_nan=False))
