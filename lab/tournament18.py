"""Run or independently re-score a controlled three-arm industry experiment."""
import argparse
import json
from pathlib import Path
from . import (blend18, economy18, paired18, panel17, program, projection18,
               residual18, runner, runway18, staffing18)


def tags(prefix):
    names={arm:prefix+arm[0] for arm in paired18.PROFILES}
    if not all(program._ID.fullmatch(n) for n in names.values()):
        raise ValueError('Invalid experiment prefix')
    return names


def first_difference(a,b):
    if len(a)!=121 or len(b)!=121:
        raise ValueError('Incomplete comparison')
    for left,right in zip(a,b,strict=True):
        if left['date']!=right['date']:
            raise ValueError('Different calendars')
        if left!=right:
            return left['date']
    return None


def ledgers(profile):
    plan=json.loads(runner.local(profile/'plan.json').read_bytes())
    text=runner.local(profile/'logs/game.log').read_text('utf8',errors='replace')
    return {c['country_id']:frames for c,frames in panel17.read(text,plan).values()}


def divergence(profiles,arms):
    rule,gpu=(ledgers(profiles[k]) for k in ('rule18','gpu18'))
    return [dict(unit=f'C{i+1:02d}',same_action=(
        arms['rule18']['rows'][cid]['target']==arms['gpu18']['rows'][cid]['target']),
        first_different_month=first_difference(rule[cid],gpu[cid]))
        for i,cid in enumerate(sorted(rule))]


def execute(node,prefix,out,baseline=None,*,separate_close=False):
    """Omit baseline for replay. Never resume a partially populated run implicitly."""
    node=runner.installed(node)[0]
    names=tags(prefix)
    profiles={k:node/'profiles'/tag for k,tag in names.items()}
    if baseline is not None:
        params=dict(months=120,replicate=0,baseline=baseline,controller='native',random='saved')
        program.check_job('decade',params)
        if any(p.exists() for p in profiles.values()):
            raise FileExistsError('A trial profile already exists')
        seed=runner.local(node/'seeds'/(baseline+'.sav'))
        frozen=projection18.freeze_opening(seed)
        if frozen['seed']!=baseline:
            raise ValueError('Wrong seed')
        from .country17 import countries
        rows=countries(seed)
        if not all(r['unique'] for r in rows):
            raise ValueError('Indistinguishable empire identities')
        for arm in ('rule18','gpu18'):
            economy18.compile_trial(names[arm],seed,rows,arm)
    out.mkdir(parents=True,exist_ok=False)
    out=runner.local(out,directory=True)
    if baseline is not None:
        runner.write(out/'before.json',frozen)
        for arm,tag in names.items():
            runner.execute(node,'decade',dict(params,controller=arm),tag=tag,total=960)
    arms={k:paired18.verify(p,k,separate_close=separate_close) for k,p in profiles.items()}
    report=paired18.compare(arms)
    report['divergence']=divergence(profiles,arms)
    report['baseline']=arms['native']['signature'][0]
    report['stock_mismatches']=sum(len(row['post_pulse_changes']) for row in report['rows'])
    report['projection_frozen_before_launch']=baseline is not None
    for k,p in profiles.items():
        if baseline is not None:
            projection18.check_opening(p,frozen)
        sub=out/k
        sub.mkdir()
        residual18.export(p,sub/'residuals')
        runner.write(sub/'blend.json',blend18.analyze(p))
        runner.write(sub/'projection.json',projection18.check_endpoint(p))
        runner.write(sub/'runway.json',runway18.analyze(p))
        runner.write(sub/'staffing.json',staffing18.snapshot(p/'save games/lab/autosave_2210.01.02.sav'))
    runner.write(out/'summary.json',report)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('node',type=Path)
    p.add_argument('prefix')
    p.add_argument('output',type=Path)
    p.add_argument('--launch-baseline',help='Installed SHA-256. Without this flag only replay completed trials.')
    p.add_argument('--separate-close',action='store_true',help='List unresolved overnight stock changes separately.')
    a=p.parse_args()
    print(json.dumps(execute(a.node,a.prefix,a.output,a.launch_baseline,
                             separate_close=a.separate_close)['summary'],indent=2))
