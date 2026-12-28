"""Offline causal-in-time correction of real 4.6.2 resource-month forecasts.

python -B -m research.replay19 --backend cuda --out work/checks/joint14/replay19

One development galaxy only. Fit on the first 60 settlements, calibrate a
downside allowance on the next 12, hold out the final 48 across *all* arms.
Month one is a separate paired switch estimate. Forecasting uses opening
budgets only, never closing rates, terminal jobs or future actions.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median
from lab import drift17,forecast18,panel17,residual18,runner

KEYS=('energy','minerals','alloys','food','consumer_goods','trade')
ARMS={'native':'dec18n','rule18':'dec18r','gpu18':'dec18g'}
BASELINE='b82b4f9467eb93626be5b0d5d17ebfae0c950f92107241d8e9774b49308adde7'
VERSION='real-budget-v19'
FIT=60
HOLD=72
MONTHS=120


def _check(value,msg):
    if not value:
        raise ValueError(msg)


def signals(history,key):
    """Return candidate corrections available at the latest opening."""
    _check(key in KEYS and len(history)>0,'Expected supported resource history')
    h=history[-7:]
    _check(all(math.isfinite(row[f]) for row in h for f in ('net','revenue','expenses')),
           'Nonfinite opening budget')
    if len(h)==1:
        return (0.,)*12
    split=drift17.correction(h)
    trend=forecast18.correction(h)
    base=split if key in ('food','consumer_goods','trade') else (
        trend if key in ('energy','minerals') else 0.)
    def changes(k):
        return [b[k]-a[k] for a,b in zip(h,h[1:])]
    net=changes('net')
    gross=changes('revenue')
    cost=changes('expenses')
    robust=median(net)
    # A stock debit from a completed purchase must not become a monthly rate.
    return (base,0.,split,trend,net[-1],median(net[-3:]),robust,
            median(gross)-median(cost),median(gross),-median(cost),
            median([0.,*net[-3:]]),robust if net[-1]*robust>0 else 0.)


def example(history,i,key):
    _check(0<=i<len(history)-1,'Need one observed settlement')
    h=history[max(0,i-6):i+1]
    x=signals(h,key)
    opening=h[-1]
    actual=history[i+1]['stock']-opening['stock']
    _check(math.isfinite(actual),'Nonfinite stock delta')
    return dict(month=i,net=opening['net'],signals=x,actual=actual)


def _estimate(rule,opening,x):
    idx,scale,cap=rule
    correction=x[idx]*scale
    return opening+(max(-cap,min(cap,correction)) if cap else correction)


def opening_effect(model,policy,resource,revenue):
    """Delta for a confirmed balanced-to-target switch. None means insufficient support."""
    _check(math.isfinite(revenue) and revenue>=0,'Invalid opening revenue')
    row=model['opening'].get(policy,{}).get(resource)
    if not row or row['countries']<4 or row['coefficient'] is None:
        return None
    return row['coefficient']*revenue


def predict(model,resource,history,switch=None):
    """Predict the next stock change. History comprises consecutive openings."""
    x=signals(history,resource)
    net=history[-1]['net']
    if switch is not None:
        _check(len(history)==1,'Do not reapply an opening switch later')
        increment=opening_effect(model,switch,resource,history[-1]['revenue'])
        _check(increment is not None,'Insufficient paired opening evidence')
        return net+increment
    return _estimate(model['resources'][resource]['rule'],net,x)


def _unique(rows,lo,hi):
    # Equal arm inputs and outcomes on the same date count once in training.
    return list({(r['month'],r['net'],r['signals'],r['actual']):r
                 for r in rows if lo<=r['month']<hi}.values())


def fit_one(xp,rows):
    """Empirical risk minimization on GPU. Model zero is the frozen blend18."""
    train=_unique(rows,1,FIT)
    calibration=_unique(rows,FIT,HOLD)
    _check(train and calibration,'Missing training/calibration intervals')
    rules=[[0,1.,0.],[1,1.,0.]]
    rules.extend([i,s,c] for i in range(2,12)
                 for s in (.25,.50,.75,1.,1.25,1.5,2.) for c in (.05,.10,.20,.50,1.,2.))
    idx,scale,cap=xp.asarray(rules,dtype=xp.float64).T
    x=xp.asarray([r['signals'] for r in train],dtype=xp.float64)
    start=xp.asarray([r['net'] for r in train],dtype=xp.float64)[:,None]
    target=xp.asarray([r['actual'] for r in train],dtype=xp.float64)[:,None]
    delta=x[:,idx.astype(xp.int32)]*scale
    estimates=start+xp.where(cap>0,xp.minimum(cap,xp.maximum(-cap,delta)),delta)
    error=xp.abs(target-estimates)
    scale=xp.maximum(xp.abs(target),xp.abs(estimates))
    missed=(error>residual18.ABS_TOL)&(error>residual18.REL_TOL*scale)
    # Score misses and bounded residuals. Isolated purchases must not dominate
    # trend learning. Prefer the prior absent a repeatable improvement.
    loss=missed.sum(0)+.1*xp.minimum(error,1.).sum(0)
    winner=int(loss.argmin())
    if float(loss[0]-loss[winner])<3. or float(error[:,winner].sum())>float(error[:,0].sum()):
        winner=0
    rule=rules[winner]
    downside=sorted(max(0.,_estimate(rule,r['net'],r['signals'])-r['actual']) for r in calibration)
    q=min(len(downside),math.ceil(.95*(len(downside)+1)))
    return dict(rule=rule,train_cases=len(train),calibration_cases=len(calibration),
                candidate_count=len(rules),downside_95=downside[q-1])


def fit_switches(xp,items):
    """Pool one paired gross-income response per country. No duplicate arms."""
    by_country={}
    for key,revenue,delta in items:
        _check(revenue>0 and math.isfinite(revenue) and math.isfinite(delta),'Poor paired observation')
        ratio=delta/revenue
        if key in by_country:
            _check(abs(by_country[key]-ratio)<1e-7,'Inconsistent repeated policy arms')
        by_country[key]=ratio
    count=len(by_country)
    if count<4:
        return dict(countries=count,coefficient=None)
    rates=xp.asarray(list(by_country.values()),dtype=xp.float64)
    # Median absolute loss, including a leave-one-country-out diagnostic.
    coeff=float(xp.median(rates))
    errors=[abs(float(xp.median(xp.concatenate((rates[:i],rates[i+1:])))-rates[i])) for i in range(count)]
    return dict(countries=count,coefficient=coeff,held_country_mae_ratio=sum(errors)/count,
                no_switch_mae_ratio=float(xp.abs(rates).mean()))


def _read(path):
    return residual18._decode(runner.local(path).read_text('utf8'))


def _verify_start(profile,plan,panel,log):
    from lab import economy18,paired18
    seed=runner.local(profile/'save games/lab/seed.sav')
    _check(runner.digest(seed)==plan['params']['baseline'],'Opening baseline changed')
    choices=plan.get('decisions',{})
    _check(not choices or set(choices)==set(panel),'Wrong switch roster')
    phases=paired18._markers(log,plan['run_id'],choices)
    policies=economy18.current(seed)
    for k,v in choices.items():
        cid=panel[k][0]['country_id']
        _check(v['country_id']==cid and policies[cid]==(v['policy'],v['before']),
               'Wrong initial policy')
    return phases


def development():
    """Only these three runs and their original authenticated evidence are admitted."""
    root=Path(__file__).resolve().parents[1]/'work'
    suite=root/'checks/joint14/suite18'
    header=_read(suite/'summary.json')
    _check(header['baseline']==BASELINE and header['months']==MONTHS and header['empires']==5,
           'Wrong development suite')
    data={}
    verified={}
    for arm,tag in ARMS.items():
        profile=runner.local(root/'tmp/lab14/profiles'/tag,directory=True)
        plan=_read(profile/'plan.json')
        result=_read(profile/'result.json')
        _check(plan['run_id']==result['run_id']==tag and result['kind']=='game'
               and plan['params']['controller']==arm==result['controller']
               and plan['params']['baseline']==result['baseline']==BASELINE
               and result['build']=='4.6.2' and result['observed']==121
               and not result['script_alerts'] and not result['late_buffered'],
               'Wrong or incomplete development run')
        raw=runner.local(profile/'logs/game.log').read_bytes()
        _check(hashlib.sha256(raw).hexdigest()==result['log_hash'],'Changed game log')
        log=raw.decode('utf8',errors='replace')
        panel=panel17.read(log,plan)
        phases=_verify_start(profile,plan,panel,log)
        roster=sorted(panel,key=lambda k:panel[k][0]['country_id'])
        receipts={v['unit']:v for v in header['rows'] if v['controller']==arm}
        _check(len(receipts)==len(roster),'Incomplete opening receipt')
        for i,k in enumerate(roster):
            receipt=receipts[f'C{i+1:02d}']
            _check(receipt['outcome']==phases.get(k,'native'),'Switch receipt mismatch')
            if arm!='native':
                _check(all(receipt[f]==plan['decisions'][k][f] for f in ('before','policy','target')),
                       'Mismatched switch')
        records=[residual18._decode(line) for line in
                 runner.local(profile/'panel_forecasts.jsonl').read_text('utf8').splitlines()]
        report,_,_,examples=residual18.compare(panel,records,recorded=True)
        folder=suite/arm/'residuals'
        receipt=_read(folder/'report.json')
        _check(receipt['controller']==arm and all(receipt[k]==v for k,v in report.items())
               and report['months']==MONTHS and report['countries']==5 and not report['totals']['all']['late'],
               'Frozen panel receipt mismatch')
        archive=folder/'examples.jsonl'
        verified[arm]=residual18.replay_examples(archive,**receipt['examples'])
        _check({json.loads(line)['id'] for line in archive.read_text('utf8').splitlines()}==set(examples),
               'Counterexamples do not match original panel')
        data[arm]={c['country_id']:frames for c,frames in panel.values()}
        _check(len(data[arm])==5,'Duplicate country')
    return data,header,verified


def switches(data,header,xp):
    # Each comparison is from the very first settlement, never a later balance.
    native=data['native']
    rows={(r['controller'],r['unit']):r for r in header['rows']}
    tasks={'economic_policy':('alloys','consumer_goods'),
           'drone_policy':('alloys','energy','food','minerals')}
    samples={p:{k:[] for k in keys} for p,keys in tasks.items()}
    for arm in ('rule18','gpu18'):
        for i,cid in enumerate(sorted(native)):
            row=rows[arm,f'C{i+1:02d}']
            base,current=native[cid],data[arm][cid]
            _check(base[0]==current[0],'Unequal paired openings')
            key=row['policy']
            if (row['outcome']!='locked' or row['before']!=key+'_balanced' or
                    row['target']!=dict(economic_policy='economic_policy_military',
                                        drone_policy='drone_policy_thinker').get(key)):
                continue
            for k in tasks[key]:
                first=base[0]['resources'][k]['revenue']
                change=current[1]['resources'][k]['stock']-base[1]['resources'][k]['stock']
                samples[key][k].append((cid,first,change))
    return {key:{k:fit_switches(xp,rows) for k,rows in values.items()} for key,values in samples.items()}


def evaluate(spec,rows,first=HOLD):
    test=[r for r in rows if r['month']>=first]
    _check(test,'Empty holdout')
    stats=dict(cases=len(test),opening_misses=0,blend_misses=0,learned_misses=0,fixed=0,
               regressions=0,opening_mae=0.,blend_mae=0.,learned_mae=0.,below_buffer=0)
    for row in test:
        actual=row['actual']
        net=row['net']
        old=net+row['signals'][0]
        new=_estimate(spec['rule'],net,row['signals'])
        for k,v in (('opening',net),('blend',old),('learned',new)):
            score=residual18._score(actual,v)
            stats[k+'_misses']+=int(not score['ok'])
            stats[k+'_mae']+=score['abs_error']/len(test)
        before,after=[residual18._score(actual,v)['ok'] for v in (old,new)]
        stats['fixed']+=int(after and not before)
        stats['regressions']+=int(before and not after)
        stats['below_buffer']+=int(actual<new-spec['downside_95'])
    return stats


def load(path):
    model=json.loads(Path(path).read_text('utf8'))
    _check(model['version']==VERSION and model['baseline']==BASELINE and
           set(model['resources'])==set(KEYS),'Unknown replay model')
    return model


def evaluate_profile(model,profile,*,on_time_only=False):
    """Read an explicitly selected new galaxy. No fitting or policy updates.

    Opening effects condition on a switch confirmed at day one. Absolute
    stock errors also include spending and events, not just the policy effect.
    """
    profile=runner.local(Path(profile),directory=True)
    plan=_read(profile/'plan.json')
    baseline=plan['params']['baseline']
    _check(model['baseline']==BASELINE and baseline!=BASELINE,'Development baseline is not independent')
    result=_read(profile/'result.json')
    raw=runner.local(profile/'logs/game.log').read_bytes()
    _check(result['run_id']==plan['run_id'] and result['baseline']==baseline and
           result['kind']=='game' and result['build']=='4.6.2' and not result['script_alerts']
           and hashlib.sha256(raw).hexdigest()==result['log_hash'],'Invalid new profile')
    log=raw.decode('utf8',errors='replace')
    panel=panel17.read(log,plan)
    phases=_verify_start(profile,plan,panel,log)
    records=[residual18._decode(line) for line in
             runner.local(profile/'panel_forecasts.jsonl').read_text('utf8').splitlines()]
    report,*_=residual18.compare(panel,records,recorded=True)
    _check(report['first_opening']=='2200.01.01' and report['months']>=2,'Missing observations')
    late={(row['forecast']['run_id'],row['forecast']['date']) for row in records if row['late']}
    _check(not late or on_time_only,'Late observations')
    opening={k:[] for k in KEYS}
    rolling={k:[] for k in KEYS}
    for unit,(_,frames) in panel.items():
        request=plan.get('decisions',{}).get(unit,{})
        switched=(phases.get(unit)=='locked' and request['policy']=='economic_policy' and
                  request['before']=='economic_policy_balanced' and
                  request['target']=='economic_policy_military')
        for key in KEYS:
            h=[f['resources'][key] for f in frames]
            if (switched and (unit,frames[0]['date']) not in late and
                    opening_effect(model,'economic_policy',key,h[0]['revenue']) is not None):
                pred=predict(model,key,h[:1],switch='economic_policy')
                delta=h[1]['stock']-h[0]['stock']
                opening[key].append((abs(delta-h[0]['net']),abs(delta-pred)))
            rolling[key].extend(example(h,i,key) for i in range(1,len(h)-1)
                                if (unit,frames[i]['date']) not in late)
    first={k:dict(cases=len(items),net_mae=sum(a for a,_ in items)/len(items),
                  switched_mae=sum(b for _,b in items)/len(items))
           for k,items in opening.items() if items}
    return dict(mode='frozen_new_profile_replay',months=report['months'],countries=len(panel),
                excluded_late_country_months=len(late),controller=result['controller'],opening_switched=first,
                rolling={k:evaluate(model['resources'][k],rows,first=1) for k,rows in rolling.items()})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend',choices=('cpu','cuda'),default='cuda')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    import numpy as xp
    device='CPU'
    if args.backend=='cuda':
        import cupy as xp
        device=xp.cuda.runtime.getDeviceProperties(xp.cuda.Device().id)['name']
        if isinstance(device,bytes):
            device=device.decode()
    data,header,verified=development()
    trained=dict(version=VERSION,baseline=BASELINE,resources={},opening=switches(data,header,xp))
    rows={}
    for key in KEYS:
        examples=[]
        for group in data.values():
            for frames in group.values():
                history=[f['resources'][key] for f in frames]
                examples.extend(example(history,i,key) for i in range(MONTHS))
        rows[key]=examples
        trained['resources'][key]=fit_one(xp,examples)
    args.out.mkdir(parents=True,exist_ok=False)
    path=args.out/'model.json'
    path.write_text(json.dumps(trained,indent=2,allow_nan=False)+'\n',encoding='utf8')
    frozen=load(path)
    report=dict(backend=args.backend,device=device,model_sha256=runner.digest(path),
                source='offline replay of three arms of one real development galaxy',
                fit_months=[2,60],opening_settlement=1,calibration_months=[61,72],
                held_settlements=[73,120],training_profiles=list(ARMS.values()),
                independently_verified_examples=verified,causal_policy_effect_proven=False,
                independent_galaxies=1,ga_used=False,deployed=False,
                holdout={k:evaluate(frozen['resources'][k],rows[k]) for k in KEYS})
    report['totals']={k:sum(v[k] for v in report['holdout'].values()) for k in
                      ('cases','opening_misses','blend_misses','learned_misses','fixed','regressions')}
    (args.out/'summary.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf8')
    print(json.dumps(report['totals']))


if __name__=='__main__':
    main()
