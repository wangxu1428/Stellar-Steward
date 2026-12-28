"""Fail-closed evidence checks, independent of displayed military power."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re

from . import advisor, attrition, civil, crisis, doctrine, fleet, observer, parity, program, progress, reconcile
from .runner import digest, local
from .saveinfo import inspect_save


def _require(ok,msg):
    if not ok:raise ValueError(msg)


def _load(path):
    return json.loads(local(path).read_text('utf8'))


def _check_inactive(path,expected):
    """Verify one unambiguous top-level Steam ID. Never resolve archive/path."""
    body=path.read_text(encoding='utf-8-sig')
    _require('\0' not in body and body.lower().count('remote_file_id')==1,
             'Missing or ambiguous Workshop ID')
    depth=0
    found=False
    for line in body.split('\n'):
        if 'remote_file_id' in line:
            _require(depth==0 and re.fullmatch(r'[ \t]*remote_file_id[ \t]*=[ \t]*"'+expected+r'"[ \t]*',line),
                     'Wrong Workshop descriptor ID')
            found=True
        # Steam descriptors use single-line quoted strings. Disallow stray
        # quotes and unbalanced blocks rather than guessing at nested IDs.
        raw=re.sub(r'"(?:[^"\\]|\\.)*"|#.*','',line)
        _require('"' not in raw,'Malformed Workshop string')
        for token in re.findall('[{}]',raw):
            depth+=1 if token=='{' else -1
            _require(depth>=0,'Malformed Workshop block')
    _require(found and depth==0,'Malformed Workshop descriptor')


def _verify_mods(profile,plan):
    expected=program.load_list(plan['template'],plan['params']['controller']).encode('utf8')
    _require(local(profile/'dlc_load.json').read_bytes()==expected,'Mod load list changed')
    root=local(profile/'mod',directory=True)
    checked=[]
    inactive=0
    for path in program._mod_files(root):
        match=re.fullmatch(r'ugc_([1-9][0-9]{0,19})\.mod',path.name) if path.parent==root else None
        if match and int(match[1])<2**64:
            _check_inactive(path,match[1])
            inactive+=1
        else:
            checked.append(path)
    _require(program._hash_files(root,checked)==plan['profile_hash'],'Mod contents changed')
    return inactive


def _trace(text,plan,*,loss=None):
    tag=plan['run_id']
    expected=plan['checkpoint_dates']
    first=expected[0]
    ctrl=program.date(plan['start']+1)
    phases=[('READY',first),('OPEN',first),('CONTROL',ctrl)]
    phases.extend(('MEASURE',date) for date in expected[1:-1])
    phases.append(('END',expected[-1]))
    actual=[]
    for line in text.splitlines():
        if 'SSTLAB|' not in line:continue
        record=line.split('SSTLAB|',1)[1].strip().split('|')
        _require(line.count('SSTLAB|')==1 and len(record)==4 and record[:2]==['1',tag],'Mixed run markers')
        actual.append(tuple(record[2:]))
    if loss:
        _require(len(actual)>=2 and actual==phases[:len(actual)] and actual[-1][1]<=loss,
                 'Missing pre-loss markers')
        _require(all(d>=loss for _,d in phases[len(actual):]),'Missing pre-loss checkpoints')
        expected=[d for kind,d in actual if kind in ('OPEN','MEASURE','END')]
    else:_require(phases==actual,'Missing, repeated or out-of-phase marker')
    frames=observer.parse_log(text,tag)
    frames=reconcile.validate_snapshots(frames,tag)
    start,stop=plan['start'],plan['stop']
    calendar=[start]+list(range(start-start%30+30,stop+1,30))
    if loss:
        calendar=[d for d in calendar if d<program.day(loss) or d==program.day(loss)==frames[-1]['days_passed']]
    _require(len(frames)==len(calendar),'Wrong number of economic snapshots')
    for i,(frame,when) in enumerate(zip(frames,calendar)):
        _require(frame['date']==program.date(when) and frame['days_passed']==when,'Settlement clock disagreement')
        _require(frame['source']==('manual' if i==0 else 'pulse'),'Unexpected sampling phase')
    fleets=fleet.parse_series(text,tag)
    diffs=parity.parse_parity_series(text,tag)
    stages=progress.parse_progress_series(text,tag)
    for name,series,dates in [('fleet',fleets,expected),('progress',stages,expected),
                              ('parity',diffs,[first,ctrl,*expected[1:]])]:
        _require([r['date'] for r in series]==dates,'Inconsistent '+name+' coverage')
    _require(all(row['is_multiplayer'] is False and row['is_ironman'] is False for row in diffs),
             'Could not establish single player, non-Ironman')
    controller=plan['params']['controller']
    if controller in program._SPRINT:
        marker='SST_ARM|'+tag+'|'+controller+'|'
        arms=[line.split('SST_ARM|',1)[1].strip() for line in text.splitlines() if 'SST_ARM|' in line]
        _require(arms==[marker[len('SST_ARM|'):]+d for d in expected] and
                 plan['policy']['sprint']['verified']=='static_round_trip','Mismatched sprint arm')
    else:_require('SST_ARM|' not in text,'Unplanned sprint arm')
    _require(all(s['policy_active']==(controller in program._ACTIVE) for s in stages),
             'Unexpected policy marker')
    if controller in doctrine.BRANCHES:
        trials=doctrine.parse_doctrine_series(text,tag)
        _require([x['date'] for x in trials]==expected and all(x['branch']==controller for x in trials),
                 'Doctrine coverage mismatch')
        for row,x in zip(stages,trials):row['doctrine']=x
    else:_require('SST_DOCTRINE|' not in text,'Unexpected doctrine experiment')
    return frames,fleets,diffs,stages


def diagnostics(report):
    """Describe observed signatures. Never impute a market order from a net residual."""
    counts=Counter()
    stock_gaps=[]
    by_resource={}
    for row in report['rows']:
        leg=row['legs'][0]
        if not row['ok']:
            closed=leg['actual']-leg['closing_net_residual']
            if not all(test['ok'] for test in leg['ledger'].values()):
                cause='flow_identity'
            elif reconcile._errors(leg['actual'],closed,report['abs_tol'],report['rel_tol'])['ok']:
                cause='matches_later_rate'
            else:
                cause='unexplained_stock_delta'
                if len(stock_gaps)<12:
                    stock_gaps.append(dict(start=row['start'],resource=row['resource'],
                                           closing_net_residual=round(leg['closing_net_residual'],6)))
            counts[cause]+=1
        name=row['resource']
        summary=by_resource.setdefault(name,dict(n=0,errors=0,absolute=0.0,worst=0.0,month=None))
        summary['n']+=1
        summary['absolute']+=row['abs_error']
        summary['errors']+=int(not row['ok'])
        if row['abs_error']>summary['worst']:
            summary['worst']=row['abs_error']
            summary['month']=row['start']
    for v in by_resource.values():
        v['mae']=round(v.pop('absolute')/v['n'],6)
        v['worst']=round(v['worst'],6)
    return {k:report[k] for k in ('model','months','compared','failed','ledger_mismatches','abs_tol','rel_tol')} | {
            'signals':dict(counts),'by_resource':by_resource,'stock_gaps':stock_gaps}


def _timeline(frames,fleets,stages):
    output=[]
    index={f['date']:f for f in frames}
    for fleet_row,stage in zip(fleets,stages):
        frame=index[fleet_row['date']]
        rec={k:fleet_row[k] for k in ('date','count','total','naval_used','naval_cap','physics','society','engineering')}
        rec.update(frame['meta'])
        rec['shipyard_base_slots']=stage['base_shipyard_slots']
        rec['researching']=stage['researching']
        rec['tech_count']=stage['values']['num_researched_techs']
        rec['events']=stage['event_counts']
        rec['resources']={k:[v['stock'],v['net']] for k,v in frame['resources'].items()
                          if k in ('alloys','energy','trade','minerals','food','consumer_goods','unity')}
        output.append(rec)
    return output


def _pressure(text,plan):
    t=plan['template']
    if t not in ('smoke','contingency'):
        _require('SSTCR|' not in text,'Unplanned crisis telemetry')
        return None
    data=crisis.parse_crisis(text,plan['run_id'])
    _require(data['mode']==('smoke' if t=='smoke' else 'challenge'),'Wrong crisis template')
    _require(not data['blocked'] and data['begin'] and data['day1_verified']
             and data['initial_wave_verified'],'Crisis spawn or second-day check failed')
    if t=='contingency':_require(data['challenge_ready'],'Invalid challenge setup')
    day=next(s for s in data['samples'] if s['phase']=='DAY1')
    latest=data['samples'][-1]
    return {k:data[k] for k in ('mode','spawn_day','first_contact_day','initial_wave_verified',
             'day1_verified','four_hubs_cleared_day','final_core_day','defeated_day','player_final_credit',
             'others_engaged','player_threshold_worlds','player_destroyed_day','solo_verified',
             'crisis_ended','challenge_won','mobile_power')} | {
             'opening_enemy':day['enemy'],'opening_mobile':[u['power'] for u in day['units'] if u['kind']=='MOBILE'],
             'opening_complete':day.get('units_complete',False),'last_enemy':latest.get('enemy'),
             'last_observation':latest['day'],'country_battles':len(data['battles']),
             'country_wins':sum(b['won'] for b in data['battles'])}


def _evidence(profile):
    plan=_load(profile/'plan.json')
    receipt=_load(profile/'launch.json')
    session=_load(profile/'session.json')
    _require(plan['run_id']==receipt['run_id']==profile.name,'Wrong run directory')
    _require(plan['program_version']==1 and receipt['rule']=='net' and receipt['rule_hash']==digest(reconcile.__file__),
             'Unexpected forecast rule')
    _require(receipt['plan_hash']==digest(profile/'plan.json') and
             receipt['commands_hash']==digest(profile/'commands_at_date.txt'),'Launch inputs changed')
    session['inactive_workshop_descriptors']=_verify_mods(profile,plan)
    info=inspect_save(local(profile/'save games/lab/seed.sav'))
    _require(info==plan['baseline_info'],'Unexpected baseline')
    start,stop=program.check_input(info,plan['template'],plan['params'])
    cmds,dates=program._schedule(start,stop,plan['template'],plan['params']['controller'],
                                 monthly=plan.get('monthly_capture')==1)
    _require((plan['start'],plan['stop'])==(start,stop) and plan['checkpoint_dates']==list(map(program.date,dates))
             and program.arguments(plan)==receipt['flags'] and
             (profile/'commands_at_date.txt').read_text('utf8').rstrip()==cmds,'Unexpected program')
    _require(session['complete'] and (session.get('loss') or session['last']==program.date(stop)),'Incomplete session')
    _require(local(profile/'logs/system.log').stat().st_size>0,'No isolated system log')
    text=local(profile/'logs/game.log').read_text('utf8',errors='replace')
    if plan.get('checkpoint_mirror')==1:
        from .panel17 import Checkpoints
        text='\n'.join(Checkpoints().merge(text.splitlines()))
    _require(re.findall(r'Game Version: [^\n]*?v([0-9.]+)',text)==[program.VERSION],'Game build not established')
    events=attrition.parse_attrition(text,plan['run_id'])
    _require(all(start<=program.day(v['date'])<=stop for v in events),'Out-of-window attrition')
    loss=next((v['date'] for v in events if v['kind']=='END_LOSS'),None)
    _require(loss==session.get('loss'),'Loss marker not confirmed')
    frames,fleets,diffs,stages=_trace(text,plan,loss=loss)
    if plan['template'] in ('orders','sensors'):
        from .orders16 import parse_orders
        errors=local(profile/'logs/error.log').read_text('utf8',errors='replace')
        _require(plan.get('orders')==1 and not re.search('sstord|sstlab_orders',errors,re.I),
                 'Order probe script error')
        daily=parse_orders(text,plan['run_id'],start=start,stop=stop)
        session['orders']=dict(days=len(daily),actions=sum(len(d['signals']) for d in daily))
        if plan['template']=='sensors':
            from .sensors17 import parse_sensors
            _require(plan.get('sensors')==1 and not re.search('sstsense|sstlab_sensors',errors,re.I),
                     'Economic probe script error')
            samples=parse_sensors(text,plan['run_id'],start,stop)
            session['orders']['sensor_frames']=len(samples)
    frozen=[json.loads(r) for r in local(profile/'forecasts.jsonl').read_text('utf8').splitlines()]
    _require(all(not row['prediction']['deltas'] for row in frozen),'Unexpected forecast overrides')
    _require(session['observations']==len(frames) and session['late']==sum(r['next_in_buffer'] for r in frozen),
             'Journal does not match log')
    meta=dict(run_id=plan['run_id'],kind='game',build=info['version'],
              seed=info['sha256'] if plan['params']['random']=='saved' else None,
              deps=dict(exe=receipt['build_hash'],version=plan['program_version'],rule=receipt['rule_hash']),
              time=receipt['opened'])
    predictions=[row['prediction'] for row in frozen]
    if plan['template'] in ('panel','decade','campaign'):
        from . import panel17,country17
        _require(plan['panel']==country17.countries(profile/'save games/lab/seed.sav'),'Roster changed')
        errors=local(profile/'logs/error.log').read_text('utf8',errors='replace')
        _require(not re.search('sstpanel|sstlab_panel',errors,re.I),'Panel probe script error')
        session['panel']=panel17.evaluate(text,plan,meta,frames,profile)
    if loss and frames[-1]['days_passed']<stop:
        _require(predictions[-1]==reconcile.freeze_prediction(frames[-1],run_id=plan['run_id']),
                 'Unsettled forecast changed')
        predictions.pop()
    session['attrition']=events
    if plan.get('casualties')==1:
        from .casualty import parse_casualty,summarize_casualty
        observed=parse_casualty(text,plan['run_id'])
        _require(all(start<=program.day(r['date'])<=stop for r in observed),'Out of range casualty')
        session['casualties']=summarize_casualty(observed)
    if 'technology' in plan:
        from .technology import parse_technology
        census=parse_technology(text,plan['run_id'],plan['technology'],allow_partial=True)
        _require([r['date'] for r in census]==[r['date'] for r in stages],'Missing science checkpoint')
        gaps=[dict(date=r['date'],offset=r['missing_mask_offset'],count=len(r['missing_ids']))
              for r in census if not r['complete']]
        session['science']=dict(checkpoints=len(census),keys=len(plan['technology']['roster']),
                                complete=not gaps,complete_checkpoints=len(census)-len(gaps),
                                excluded_checkpoints=gaps,
                                census_digest=plan['technology']['digest'],
                                end_date=census[-1]['date'],end_known=len(census[-1]['researched']))
    if plan.get('civil')==1:
        pulses=civil.parse_civil(text,plan['run_id'])
        _require([item['date'] for item in pulses]==[frame['date'] for frame in frames[1:]],
                 'Incomplete monthly civil series')
        session['civil']=dict(months=len(pulses),
            actual_deficit_months={key:sum(r['actual_deficit'][key] for r in pulses) for key in civil.RESOURCES},
            deficit_situation_months={key:sum(r['deficit'][key] for r in pulses) for key in civil.RESOURCES},
            months_with_risk=sum(bool(r['risks']) for r in pulses),
            first_timer=next((r['date'] for r in pulses if any(p['unrest_timer'] for p in r['risks'])),None),
            first_revolt=next((r['date'] for r in pulses if r['situations']),None),
            revolt_months=sum(bool(r['situations']) for r in pulses))
    if 'exit_code' in session and session['closure']!='stopped_after_grace':
        _require(session['exit_code']==0,'Game exited abnormally')
    session['advisor']=[]
    if 'advisor' in plan:
        spec=plan['advisor']
        _require(plan['params']['controller']=='advisor' and not spec['missing'],'Incomplete advisor')
        rows=advisor.parse_advisor_series(text,plan['run_id'],spec)
        _require([x['date'] for x in rows]==[x['date'] for x in stages]
                 and all(x['clean'] and not x['missing'] for x in rows),'Advisor coverage incomplete')
        if 'technology' in plan and spec['version']>=3:
            session['science']['verified_advice']=[advisor.check_hand(x['pages'],s,plan['technology'])
                                                   for x,s in zip(rows,census,strict=True)]
        session['advisor']=rows
    pressure=None
    if not loss or 'SSTCR|' in text:pressure=_pressure(text,plan)
    if loss and pressure:
        pressure['challenge_won']=False
    return plan,session,frames,fleets,diffs,stages,meta,predictions,pressure


def audit(profile,*,fixtures=True):
    """Return a compact report. The private evidence package stays on the node."""
    profile=local(profile,directory=True)
    plan,session,frames,fleets,diffs,stages,meta,predictions,pressure=_evidence(profile)
    report=reconcile.reconcile(frames,meta,predictions=predictions,fixture_dir=profile/'regressions' if fixtures else None)
    history=_timeline(frames,fleets,stages)
    milestones=[r for r in history if program.day(r['date'])%3600==0 or r in (history[0],history[-1])]
    err=local(profile/'logs/error.log').read_text('utf8',errors='replace')
    suspect=sum(bool(re.search(r'(?i)sst(?:ew|lab|obs|adv|cr|cv|progress|attrition|parity|doctrine|[_.])|stellar_steward',line)) for line in err.splitlines())
    if plan['params']['controller']=='advisor':
        _require(session['advisor'] and not suspect,'Advisor failed engine validation')
    active=sorted({k for row in diffs for k in row['active']})
    forecast=None
    if 'prior' in plan:
        from .bills16 import score
        forecast=score(profile,profile.parent.parent)
        if 'commission' in plan:
            from .commission16 import verify
            forecast['with_production']=verify(profile,plan,frames,meta)
    return dict(run_id=plan['run_id'],template=plan['template'],controller=plan['params']['controller'],
                order_forecast=forecast,
                build=meta['build'],baseline=plan['params']['baseline'],random=plan['params']['random'],
                profile_hash=plan['profile_hash'],log_hash=digest(profile/'logs/game.log'),kind='game',
                inactive_workshop_descriptors=session['inactive_workshop_descriptors'],
                seconds=session['elapsed'],seconds_to_open=session['markers'][1]['seconds'],
                late_buffered=session['late'],observed=len(frames),economy=diagnostics(report),
                orders=session.get('orders'),
                panel=session.get('panel'),
                error_lines=len(err.splitlines()),script_alerts=suspect,
                advisor=session['advisor'],closure=session.get('closure'),exit_code=session.get('exit_code'),
                civil=session.get('civil'),
                science=session.get('science'),casualties=session.get('casualties'),
                active_difficulty_modifiers=active,unknown_difficulty_rows=sum(bool(x['unknown']) for x in diffs),
                loss_date=session.get('loss'),last_date=frames[-1]['date'],
                attrition=dict(Counter(event['kind'] for event in session['attrition'])),
                doctrine_outcomes=dict(Counter(x['doctrine']['status'] for x in stages if 'doctrine' in x)),
                policy_flag=stages[-1]['policy_active'],policy_effect_verified=False,
                controller_verified=False,milestones=milestones,pressure=pressure,
                # Neither anonymous logs nor one controller can certify a fair win.
                certified=False)


def paired_calibration(report):
    """Score both frozen forecasts separately on the same matched months."""
    _require(report['mode']=='B-A','Expected a matched comparison')
    failed=[0,0]
    masked=0
    first=None
    for row in report['rows']:
        _require(len(row['legs'])==2,'Need two observed trajectories')
        misses=[]
        for i,leg in enumerate(row['legs']):
            score=reconcile._errors(leg['actual'],leg['predicted'],report['abs_tol'],report['rel_tol'])
            if not score['ok']:
                failed[i]+=1
                misses.append(dict(run=i,actual=score['actual'],predicted=score['predicted']))
        if row['ok'] and misses:
            masked+=1
            if first is None:
                first=dict(start=row['start'],resource=row['resource'],misses=misses)
    return dict(difference_ok=report['ok'],predictions_ok=bool(report['rows']) and not any(failed),
                failed_by_run=failed,masked_rows=masked,first_masked=first)


def compare(left,right,*,fixtures=None):
    paths=[local(p,directory=True) for p in (left,right)]
    def receipts():return [digest(local(p/'logs/game.log')) for p in paths]
    before=receipts()
    a,b=map(_evidence,paths)
    _require(before==receipts(),'Changing logs cannot be paired')
    for k in ('template','start','stop'):
        _require(a[0][k]==b[0][k],'Different scenarios')
    _require(a[0]['params']['replicate']==b[0]['params']['replicate'],'Different replicates')
    # Both complete trajectories remain on disk. A run that ends in
    # destruction may have fewer records. Only compare common settlements
    # and matching annual measurements, never carry a lost state forward.
    n=min(len(a[2]),len(b[2]))
    _require(n>=2,'No shared interval')
    report=reconcile.compare_ab(a[2][:n],b[2][:n],a[6],b[6],
                                predictions_a=a[7][:n-1],predictions_b=b[7][:n-1],fixture_dir=fixtures)
    milestones=[(u,v,s,t) for u,v,s,t in zip(a[3],b[3],a[5],b[5])
                if u['date']==v['date']==s['date']==t['date'] and u['date']<=a[2][n-1]['date']]
    _require(milestones,'No matched annual observation')
    u,v,s,t=milestones[-1]
    hashes=dict(player_sha256=a[6]['seed'],automated_sha256=b[6]['seed'])
    difficulty=[parity.compare_parity(x,y,**hashes)['status'] for x,y in zip(a[4],b[4])]
    return dict(baseline=hashes['player_sha256'],from_controller=a[0]['params']['controller'],
                from_log_hash=before[0],to_log_hash=before[1],paired_through=a[2][n-1]['date'],
                final_comparison_date=u['date'],censored=bool(a[1].get('loss') or b[1].get('loss')),
                losses=[q[1].get('loss') for q in (a,b)],
                to_controller=b[0]['params']['controller'],compared=report['compared'],failed=report['failed'],
                calibration=paired_calibration(report),
                first_two_difficulty=difficulty[:2],difficulty_summary=dict(Counter(difficulty)),
                matched_input=True,contrast=('repeat' if a[0]['params']['controller']==b[0]['params']['controller']
                                             else 'controllers'),
                random_stream_identity_proven=False,causal_effect_proven=False,
                final_mobile_difference=v['total']-u['total'],
                final_tech_difference=t['values']['num_researched_techs']-s['values']['num_researched_techs'])
