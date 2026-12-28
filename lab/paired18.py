"""Paired ten-year laboratory outcomes. Only anonymized metrics leave the profiles.

Run python -B -m lab.paired18 --native-only for an initial evidence check.
Omit --native-only to require all three runs. A country is a paired unit in
one shared galaxy, not an independent sample from another game.
"""
import argparse
import csv
import json
import math
from pathlib import Path
from collections import Counter

from . import audit, economy18, ends18, panel17, program, runner

ROOT=Path(__file__).resolve().parents[1]
PROFILES={'native':'dec18n','rule18':'dec18r','gpu18':'dec18g'}
SCIENCE=('physics_research','society_research','engineering_research')
DELTA_FIELDS=('alloys_net_sum','consumer_goods_net_sum','alloys_stock','consumer_goods_stock',
              'tech_count','tech_levels','science_monthly_end','military_power','military_ships',
              'used_naval_capacity','num_pops','assigned','civilian','district_levels','buildings',
              'colonies','empire_size')


def _check(ok,message):
    if not ok:
        raise ValueError(message)


def _read(path):
    return json.loads(runner.local(path).read_text('utf8'))


def _markers(text,tag,choices):
    """Require exactly one decision per target following opening measurement."""
    seen={}
    opened=False
    for line in text.splitlines():
        if f'SSTLAB|1|{tag}|OPEN|2200.01.01' in line:
            opened=True
        if 'SSTECON|' not in line:
            continue
        _check(opened and line.count('SSTECON|')==1,'Out-of-order economic policy')
        key,date,target,phase=line.split('SSTECON|',1)[1].strip().split('|')
        _check(key in choices and key not in seen and date=='2200.01.01','Incorrect decision owner/date')
        expected=choices[key]
        _check(expected['target']==target,'Incorrect policy option')
        keeper=expected['before']==target
        _check(phase=='keep' if keeper else phase in ('blocked','locked','unconfirmed'),
               'Unexpected policy outcome')
        seen[key]=phase
    _check(set(seen)==set(choices),'Missing decision result')
    return seen


def _match(frame,save,*,separate_close=False):
    """Reconcile pulse balances and stocks to independently decoded save."""
    _check(frame['meta']['colonies']==save['colonies'],'Colony mismatch')
    differences={}
    for k,r in frame['resources'].items():
        for column in ('net','stock'):
            delta=save[column].get(k,0)-r[column]
            if abs(delta)<=0.0001:
                continue
            _check(column=='stock' and separate_close and math.isfinite(delta),
                   'Pulse and save disagree for '+k+' '+column)
            differences[k]=round(delta,5)
    _check(not save['budget_residuals'],'Income/expense mismatch in save')
    return differences


def _metrics(frames,first,end,*,separate_close=False,months=120):
    _check(len(frames)==months+1 and all(f['date']==program.date(i*30)
           and f['days_passed']==i*30 for i,f in enumerate(frames)),'Incomplete ledger')
    _match(frames[0],first)
    differences=_match(frames[-1],end,separate_close=separate_close)
    _check(first['country_id']==end['country_id'] and first['origin']==end['origin'],
           'Different country at finish')
    out=dict(stock_matches_next_day=not differences,post_pulse_changes=differences)
    for resource in ('alloys','consumer_goods'):
        actual=[f['resources'][resource] for f in frames[1:]]
        for field in ('net','revenue','expenses'):
            out[resource+'_'+field+'_sum']=round(math.fsum(x[field] for x in actual),5)
        out[resource+'_stock']=actual[-1]['stock']
        out[resource+'_negative_months']=sum(x['net']<0 for x in actual)
    for k in ('military_power','used_naval_capacity','military_ships','empire_size','num_pops',
              'tech_count','tech_levels','colonies','assignment_gap'):
        out[k]=end[k]
    out.update(tech_gained=end['tech_count']-first['tech_count'],
               science_monthly_end=round(math.fsum(end['net'].get(k,0) for k in SCIENCE),5),
               civilian=end['jobs'].get('civilian',0),assigned=sum(end['jobs'].values()),
               buildings=sum(end['buildings'].values()),district_levels=sum(end['districts'].values()))
    return out


def verify(profile,controller,*,separate_close=False):
    """Validate original logs, hashes, opening policies and independent terminal save."""
    path=runner.local(profile,directory=True)
    plan=_read(path/'plan.json')
    launch=_read(path/'launch.json')
    result=_read(path/'result.json')
    args=plan['params']
    _check(controller in PROFILES and plan['template'] in ('decade','campaign') and args['controller']==controller
           and args['months'] in (120,240) and args['random']=='saved','Unexpected experiment')
    months=args['months']
    _check(months==120 or plan['template']=='campaign' and plan.get('monthly_capture')==1,
           'Twenty-year trials require monthly saves')
    _check(launch['build_hash']==runner.installed(path.parents[1])[3],'Executable changed')
    report=audit.audit(path,fixtures=False)
    for k in ('run_id','build','log_hash','baseline','controller','panel','observed','last_date'):
        _check(report[k]==result[k],'Recorded result changed: '+k)
    _check(report['kind']=='game' and report['observed']==months+1 and not report['loss_date']
           and not report['script_alerts'] and report['last_date']==program.date(months*30),'Incomplete game')
    folder=path/'save games/lab'
    start=runner.local(folder/'seed.sav')
    date='2210.01.02'
    if plan.get('monthly_capture')==1:
        from .archive24 import files
        terminal=list(files(path,plan))[-1]
        date=program.date(months*30)
    else:
        terminal=runner.local(folder/'autosave_2210.01.02.sav')
    seed=ends18.snapshot(start)
    final=ends18.snapshot(terminal)
    _check(seed['date']=='2200.01.01' and final['date']==date
           and seed['sha256']==args['baseline']==report['baseline']
           and seed['version']==final['version']==report['build']==program.VERSION,'Wrong saves')
    initial={r['country_id']:r for r in seed['countries']}
    last={r['country_id']:r for r in final['countries']}
    _check(plan['panel']==seed['countries'] or all(
        all(initial[r['country_id']][k]==v for k,v in r.items()) for r in plan['panel']),
        'Wrong country roster')
    text=runner.local(path/'logs/game.log').read_text('utf8',errors='replace')
    ledgers=panel17.read(text,plan)
    _check(len(ledgers)==len(initial)==len(plan['panel'])
           and {r['country_id'] for r,_ in ledgers.values()}==set(initial)
           and initial.keys()<=last.keys(),'Unmatched countries')
    before=economy18.current(start)
    after=economy18.current(terminal)
    decisions=plan.get('decisions',{})
    if controller=='native':
        _check(not decisions,'Unexpected intervention')
    else:
        script,expected=economy18.compile_trial(plan['run_id'],start,plan['panel'],controller)
        _check(expected==decisions and set(decisions)==set(ledgers),'Different opening strategy')
        source=runner.local(path/'mod/stellar_steward_observer/events/sstlab_events.txt').read_text('utf8')
        _check(script in source,'Strategy body changed')
    markers=_markers(text,plan['run_id'],decisions)
    execution={}
    if plan['template']=='campaign':
        from .actions19 import check_campaign
        body=runner.local(path/'mod/stellar_steward_observer/events/sstlab_events.txt').read_text('utf8')
        execution=check_campaign(path,plan,text,body,path.parents[1]/'bin')
    rows={}
    openings={}
    for key,(country,frames) in ledgers.items():
        cid=country['country_id']
        policy,option=before[cid]
        final_policy,finish=after[cid]
        _check(policy==final_policy,'Changed economic policy family')
        target=decisions[key]['target'] if decisions else None
        phase=markers.get(key,'native')
        rows[cid]=dict(controller=controller,origin=country['origin'],authority=country['authority'],
                       policy=policy,before=option,target=target,outcome=phase,
                       kept=phase=='keep',blocked=phase=='blocked',end_option=finish,
                       target_at_end=finish==target if decisions else None,
                       **_metrics(frames,initial[cid],last[cid],separate_close=separate_close,months=months))
        openings[cid]=frames[0]
    _check(runner.digest(terminal)==final['sha256'] and runner.digest(path/'logs/game.log')==report['log_hash'],
           'Evidence changed during check')
    return dict(template=plan['template'],execution=execution,terminal_date=date,months=months,
                signature=(args['baseline'],args['replicate'],launch['build_hash'],seed['version'],
                           launch['flags'],plan['panel_rule'],plan['trend_rule'],plan['template']),
                openings=openings,rows=rows)


def compare(arms):
    _check(set(arms)=={'native'} or set(arms)==set(PROFILES),'Missing trial')
    baseline=arms['native']
    _check(all(r.get('template')==baseline.get('template') for r in arms.values()),
           'Cannot mix campaign and decade')
    rows=[]
    for name,arm in arms.items():
        _check(arm.get('months')==baseline.get('months') and arm.get('terminal_date')==baseline.get('terminal_date')
               and arm['signature']==baseline['signature'] and arm['openings']==baseline['openings']
               and arm['rows'].keys()==baseline['rows'].keys(),'Not the same opening conditions')
        for n,cid in enumerate(sorted(arm['rows'])):
            row=arm['rows'][cid]
            _check(row['controller']==name,'Mislabeled controller')
            ref=baseline['rows'][cid]
            delta={'delta_'+k:round(row[k]-ref[k],5) for k in DELTA_FIELDS}
            rows.append(dict(unit=f'C{n+1:02d}',**row,**delta))
    summary={}
    for name,arm in arms.items():
        trials=list(arm['rows'].values())
        totals={k:round(math.fsum(r[k] for r in trials),5) for k in DELTA_FIELDS}
        totals['outcomes']=dict(Counter(r['outcome'] for r in trials))
        summary[name]=totals
    return dict(version=baseline['signature'][3],template=baseline.get('template','decade'),
                months=baseline.get('months',120),empires=len(baseline['rows']),
                first_settlement='2200.02.01',last_settlement=program.date(30*baseline.get('months',120)),
                terminal_save=baseline.get('terminal_date','2210.01.02'),
                paired_single_galaxy=True,causal_effect_proven=False,summary=summary,rows=rows)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--native-only',action='store_true')
    ap.add_argument('--separate-close',action='store_true',
                    help='Report next-day stock changes separately. All opening and net checks remain mandatory.')
    ap.add_argument('--node',type=Path,default=ROOT/'work/tmp/lab14')
    ap.add_argument('--output',type=Path,default=ROOT/'work/checks/joint14/paired18')
    for k,v in PROFILES.items():ap.add_argument('--'+k,default=v)
    args=ap.parse_args()
    names=['native'] if args.native_only else list(PROFILES)
    runs={}
    for name in names:
        tag=getattr(args,name)
        _check(program._ID.fullmatch(tag),'Invalid run name')
        runs[name]=verify(args.node/'profiles'/tag,name,separate_close=args.separate_close)
    report=compare(runs)
    args.output.mkdir(exist_ok=True,parents=True)
    directory=runner.local(args.output,directory=True)
    base=directory/('native' if args.native_only else 'paired18')
    base.with_suffix('.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n','utf8')
    with base.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as file:
        writer=csv.DictWriter(file,fieldnames=list(report['rows'][0]))
        writer.writeheader()
        writer.writerows(report['rows'])
    print(json.dumps(report['summary'],indent=2))


if __name__=='__main__':
    main()
