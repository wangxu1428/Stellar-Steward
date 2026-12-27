"""Anonymous outcome grading for audited Stellaris 4.6.2 Contingency runs.

The caller supplies lab.audit.audit(), the corresponding plan, parse_crisis()
and parse_progress_series() results. from_profile() reads these without
creating fixtures. A positive result is a witnessed campaign contribution
with no observed bonus in paired samples. It never certifies solo play,
controller identity, a causal policy effect or an unobserved interval.
"""
from __future__ import annotations

from collections import Counter
import json
import math
from pathlib import Path
import re

from lab import audit, program
from lab.crisis import parse_crisis
from lab.progress import parse_progress_series
from lab.runner import digest, local


TARGET = program.CRISIS_DAY
_HASH = re.compile('[0-9a-f]{64}')
_CLEAN = {'no_observed_bonus', 'no_observed_bonus_on_human_country'}
_PREFLIGHT = {'player','ga','scale','type','fresh','signal','scope','hub1','hub2','hub3','hub4'}
_RANK = {'pre_trigger_loss': 0, 'post_trigger_loss': 1, 'no_encounter': 2,
         'engaged': 3, 'partial_hubs': 4, 'other_clear': 5, 'player_clear': 6}


class _Reject(Exception):
    pass


def _require(condition, reason='conflicting_records', status='insufficient_evidence'):
    if not condition:
        raise _Reject(status, reason)


def _count(x):
    _require(type(x) is int and x >= 0)
    return x


def _hash(x):
    return isinstance(x, str) and _HASH.fullmatch(x) is not None


def _base():
    return dict(status='insufficient_evidence', reason='missing_evidence', won=False,
                solo_verified=False, certified=False, paired_no_observed_bonus=False,
                evidence=0, end_day=None, loss_day=None, contact_day=None, clear_day=None,
                player_hub_thresholds=0, player_core_threshold=False, others_engaged=False,
                battles=0, battles_won=0, at_trigger=None, last_progress=None)


def _setup(report, plan):
    _require(report['kind']=='game', 'non_game')
    _require(report['template'] in ('contingency', 'smoke') and report['build']==program.VERSION,
             'scenario', 'setup_mismatch')
    if plan is None:
        return None
    _require(plan['run_id']==report['run_id'] and plan['profile_hash']==report['profile_hash']
             and _hash(report['log_hash']) and _hash(report['profile_hash']), 'unmatched_audit')
    params, info = plan['params'], plan['baseline_info']
    _require(plan['template']==report['template'] and plan['program_version']==1
             and all(params[k]==report[k] for k in ('random', 'controller', 'baseline')),
             'plan_conflict', 'setup_mismatch')
    try:
        start, stop = program.check_input(info, plan['template'], params)
    except (ValueError, KeyError, TypeError):
        raise _Reject('setup_mismatch', 'galaxy_or_start')
    # Python equates True with 1. Reject a malformed galaxy configuration.
    for key, value in program.CHALLENGE.items():
        if type(value) in (int, float):
            _require(type(info['galaxy'][key]) in (int, float), 'galaxy_type', 'setup_mismatch')
        elif type(value) is bool:
            _require(info['galaxy'][key] is value, 'galaxy_type', 'setup_mismatch')
    _require(type(info['additional_crisis_strength']) in (int, float) and
             type(info['player_count']) is int and start==plan['start']==0 and
             stop==plan['stop'], 'window', 'setup_mismatch')
    dates = [*range(start, stop, 360), stop]
    _require(plan['checkpoint_dates']==[program.date(d) for d in dates],
             'checkpoint_plan', 'setup_mismatch')
    return stop


def _parity(report, paired, count):
    # The short audit alone cannot prove absence of player bonuses. A pair
    # must be bound to this particular log, not merely to a common start save.
    if not (report.get('active_difficulty_modifiers')==[] and
            type(report.get('unknown_difficulty_rows')) is int and report['unknown_difficulty_rows']==0
            and isinstance(paired, dict) and paired.get('matched_input') is True
            and report.get('random')=='saved' and _hash(report.get('baseline'))
            and paired.get('baseline')==report['baseline'] and _hash(report.get('log_hash'))
            and paired.get('to_log_hash')==report['log_hash']
            and paired.get('to_controller')==report.get('controller')
            and paired.get('from_controller') in ('passive','advisor')):
        return False
    summary = paired.get('difficulty_summary')
    first = paired.get('first_two_difficulty')
    return bool(isinstance(summary, dict) and set(summary)<=_CLEAN
                and all(type(n) is int and n>0 for n in summary.values())
                and sum(summary.values())==count+1 and isinstance(first, list) and len(first)==2
                and not Counter(first)-Counter(summary))


def _progress(report, steps, end, loss):
    expected = [*range(0, end, 360), end] if loss is None else list(range(0, loss, 360))
    if loss is not None and loss%360==0 and report['milestones'][-1]['date']==program.date(loss):
        expected.append(loss)
    _require(expected, 'no_checkpoints', 'incomplete_log')
    milestones = report['milestones']
    actual = [program.day(row['date']) for row in milestones]
    _require(actual==[d for d in expected if d%3600==0 or d==expected[-1]],
             'milestones', 'incomplete_log')
    points = {}
    for stamp, row in zip(actual, milestones):
        power = row['total']
        _require(type(power) in (int,float) and math.isfinite(power) and power>=0)
        points[stamp] = dict(day=stamp, colonies=_count(row['colonies']),
                             technologies=_count(row['tech_count']),
                             shipyards=_count(row['shipyard_base_slots']),
                             display_power=power)
    if steps is not None:
        _require([program.day(v['date']) for v in steps]==expected,
                 'progress_coverage', 'incomplete_log')
        for stamp, row in zip(expected, steps):
            v = row['values']
            _require(row['tag']==report['run_id'] and _count(v['days_passed'])==stamp
                     and row['policy_active'] is report['policy_flag'], 'progress_identity')
            tech, yards = _count(v['num_researched_techs']), _count(row['base_shipyard_slots'])
            if stamp in points:
                _require((tech,yards)==(points[stamp]['technologies'],points[stamp]['shipyards']),
                         'progress_mismatch')
    return len(expected), points.get(TARGET), points[expected[-1]]


def _pressure(report, crisis, end, loss, smoke, out):
    p = report['pressure']
    target = 0 if smoke else TARGET
    _require(p and p['mode']==('smoke' if smoke else 'challenge') and p['spawn_day']==target,
             'missing_or_wrong_trigger', 'incomplete_log' if not p else 'setup_mismatch')
    _require(p['day1_verified'] is True and p['initial_wave_verified'] is True,
             'opening_wave', 'incomplete_log')
    last = _count(p['last_observation'])
    _require(end<=last<=(loss if loss is not None else end) and last>=target+1,
             'crisis_cutoff', 'incomplete_log')
    ceiling = loss if loss is not None else end
    for k in ('first_contact_day','four_hubs_cleared_day','final_core_day','defeated_day','player_destroyed_day'):
        if p[k] is not None:
            _require(target<=_count(p[k])<=ceiling, 'event_window')
    _require(p['player_destroyed_day'] in (None,loss), 'loss_conflict')
    for k in ('player_final_credit','others_engaged','crisis_ended','challenge_won'):
        _require(type(p[k]) is bool)
    hits = p['player_threshold_worlds']
    _require(all(1<=_count(i)<=5 for i in hits) and hits==sorted(set(hits)))
    out.update(contact_day=p['first_contact_day'], clear_day=p['defeated_day'],
               player_hub_thresholds=len(set(hits)&{1,2,3,4}), player_core_threshold=5 in hits,
               battles=_count(p['country_battles']), battles_won=_count(p['country_wins']),
               others_engaged=p['others_engaged'])
    _require(out['battles_won']<=out['battles'])
    if crisis is None:
        return
    _require(crisis['run_id']==report['run_id'] and crisis['blocked'] is False and
             crisis['location_disclosed'] is False, 'unverified_launch')
    pre = crisis['preflight']
    _require(pre['day']==target and pre['scale']==25 and set(pre['checks'])==_PREFLIGHT
             and all(x is True for x in pre['checks'].values()), 'preflight', 'setup_mismatch')
    _require(crisis['begin']['day']==target and crisis['begin']['scale']==25 and
             (smoke or crisis['challenge_ready'] is True), 'preflight', 'setup_mismatch')
    for key in ('mode','spawn_day','first_contact_day','day1_verified','initial_wave_verified',
                'four_hubs_cleared_day','final_core_day','defeated_day','player_destroyed_day',
                'player_final_credit','others_engaged','player_threshold_worlds','crisis_ended',
                'challenge_won'):
        _require(p[key]==crisis[key], 'crisis_conflict')
    samples = crisis['samples']
    _require(samples and samples[-1]['day']==last and
             [s['day'] for s in samples if s['phase']=='DAY1']==[target+1]
             and samples[0]['day']==target and samples[0]['phase']=='SAMPLE'
             and all(s['scale']==25 for s in samples)
             and all(a['day']<=b['day'] for a,b in zip(samples,samples[1:])),
             'crisis_samples', 'incomplete_log')
    second = next(s for s in samples if s['phase']=='DAY1')
    _require(second['enemy']==p['opening_enemy'] and second['flags_ok'] is True
             and samples[0]['flags_ok'] is True and p['last_enemy']==samples[-1].get('enemy'),
             'enemy_snapshot_conflict')
    _require(p['opening_complete'] is True and second.get('units_complete') is True,
             'opening_fleet_coverage','incomplete_log')
    monthly = [s['day'] for s in samples if s['phase']=='MONTH' and s['day']>target]
    _require(monthly==list(range(target+30,end+1,30)), 'missing_crisis_month', 'incomplete_log')
    battles, actions = crisis['battles'], crisis['bombardments']
    _require(len(battles)==out['battles'] and sum(row['won'] for row in battles)==out['battles_won'])
    _require(all(target<=_count(row['day'])<=ceiling for row in (*battles,*actions)), 'late_event')
    _require(hits==sorted({a['world'] for a in actions if a['side']=='PLAYER' and a['phase']=='THRESHOLD'}),
             'threshold_conflict')
    _require(p['others_engaged'] or not any(a['side']=='OTHER' for a in actions), 'allied_credit')
    endings = [s for s in samples if s.get('defeated')]
    _require((endings[0]['day'] if endings else None)==p['defeated_day'], 'defeat_conflict')
    if endings:
        _require(all(s.get('defeated') is True and s.get('flags_ok') is False and 'enemy' not in s
                     for s in samples if s['day']>p['defeated_day']), 'reversed_defeat')


def _grade(out, report, plan, crisis, steps, parity):
    stop = _setup(report,plan)
    smoke = report['template']=='smoke'
    loss = None if report['loss_date'] is None else program.day(report['loss_date'])
    end = program.day(report['last_date'])
    out.update(end_day=end,loss_day=loss)
    _require(_count(report['attrition'].get('END_LOSS',0))==int(loss is not None),
             'loss_marker', 'incomplete_log')
    _require(end%30==0 and _count(report['observed'])==end//30+1,
             'economic_coverage', 'incomplete_log')
    if loss is None:
        _require(stop is None or end==stop, 'early_cutoff', 'incomplete_log')
    else:
        _require(0<=loss-end<=30 and (stop is None or loss<=stop),
                 'loss_coverage', 'incomplete_log')
    count, trigger, final = _progress(report,steps,end,loss)
    out.update(at_trigger=trigger,last_progress=final)
    if loss is not None and loss<TARGET and not smoke:
        _require(report['pressure'] is None and crisis is None, 'premature_crisis')
    elif loss is None or loss>TARGET or report['pressure'] is not None:
        _pressure(report,crisis,end,loss,smoke,out)
    if smoke:
        return 'calibration','pretrigger_smoke'
    _require(plan is not None,'missing_plan')
    _require(_count(report['script_alerts'])==0,'script_alerts')
    _require(not report.get('active_difficulty_modifiers'), 'active_bonus', 'setup_mismatch')
    _require(report.get('active_difficulty_modifiers')==[], 'missing_bonus_records')
    paired = _parity(report,parity,count)
    detailed = steps is not None and (crisis is not None or loss is not None and loss<TARGET)
    out.update(paired_no_observed_bonus=paired, evidence=1+int(detailed)+int(detailed and paired))
    if loss is not None:
        return ('pre_trigger_loss' if loss<TARGET else 'post_trigger_loss'), 'terminal_loss'

    p = report['pressure']
    _require(trigger and final['colonies']>0, 'survival_unconfirmed')
    cleared = p['defeated_day']
    if cleared is not None:
        _require(p['crisis_ended'] and all(v is not None and TARGET<v<=cleared
                 for v in (p['four_hubs_cleared_day'],p['final_core_day'])), 'incomplete_ending')
        _require(crisis and crisis['survived'] is True, 'survival_unconfirmed')
        last = crisis['samples'][-1]
        _require(last.get('defeated') is True and last.get('survived') is True
                 and last.get('flags_ok') is False and 'enemy' not in last, 'missing_end_flags')
        actions = crisis['bombardments']
        _require(all(a['day']<=cleared for a in actions), 'late_contribution')
        if not p['player_final_credit']:
            other = any(a['side']=='OTHER' and a['world']==5 and a['phase']=='THRESHOLD' for a in actions)
            _require(other and p['others_engaged'] and not p['challenge_won']
                     and not any(s.get('final_credit') for s in crisis['samples']), 'ambiguous_credit')
            return 'other_clear','other_core_contribution'
        _require(p['challenge_won'] and last.get('final_credit') is True
                 and out['contact_day'] is not None and out['contact_day']<=cleared,
                 'unconfirmed_participation')
        _require(out['player_hub_thresholds']==4 and out['player_core_threshold']
                 and all(a['day']>=p['final_core_day'] if a['world']==5
                         else a['day']<=p['four_hubs_cleared_day']
                         for a in actions if a['phase']=='THRESHOLD' and a['side']=='PLAYER'),
                 'partial_credit')
        _require(detailed and paired, 'bonus_or_coverage_unknown')
        out['won']=True
        return 'player_clear','observed_campaign_credit'
    _require(not (p['crisis_ended'] or p['challenge_won'] or p['player_final_credit']), 'missing_defeat')
    _require(p.get('last_enemy') is not None, 'missing_terminal_enemy')
    if out['player_hub_thresholds']:
        return 'partial_hubs','bombardment_threshold_only'
    if out['contact_day'] is not None or out['battles'] or (
            crisis and any(a['side']=='PLAYER' for a in crisis['bombardments'])):
        return 'engaged','no_defeat_observed'
    return 'no_encounter','no_player_contact_observed'


def classify(report, *, plan=None, crisis=None, steps=None, parity=None):
    """Grade a single audited run. Output only fixed codes, booleans and numbers."""
    out = _base()
    try:
        status, reason = _grade(out,report,plan,crisis,steps,parity)
    except _Reject as e:
        status, reason = e.args
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
        status, reason = 'insufficient_evidence','malformed_evidence'
    out.update(status=status, reason=reason)
    if status not in _RANK:
        out.update(won=False, evidence=0)
    return out


def _load(profile, control):
    """Read a closed laboratory session. Do not create, repair or rewrite evidence."""
    try:
        path = local(Path(profile),directory=True)
        def read(name):
            return local(path/name).read_text('utf8',errors='replace')
        plan = json.loads(read('plan.json'))
        if plan['template'] not in ('contingency','smoke'):
            return {'error':'setup_mismatch'}
        try:
            program.check_input(plan['baseline_info'],plan['template'],plan['params'])
        except ValueError:
            return {'error':'setup_mismatch'}
        if json.loads(read('session.json')).get('complete') is not True:
            return {'error':'incomplete_log'}
        report = audit.audit(path, fixtures=False)
        text = read('logs/game.log')
        tag = report['run_id']
        steps = parse_progress_series(text,tag)
        crisis = parse_crisis(text,tag) if 'SSTCR|' in text else None
        paired = None
        if control is not None:
            try:
                other = local(Path(control),directory=True)
                if other!=path:
                    paired = audit.compare(other,path,fixtures=None)
                    paired['to_log_hash']=report['log_hash']
            except (ValueError,OSError,KeyError,TypeError):
                paired = None
        if digest(local(path/'logs/game.log'))!=report['log_hash']:
            return {'error':'insufficient_evidence'}
        return dict(report=report,plan=plan,crisis=crisis,steps=steps,parity=paired)
    except (OSError,ValueError,TypeError,AttributeError,KeyError,IndexError,OverflowError):
        return {'error':'incomplete_log'}


def _result(case):
    if isinstance(case,dict) and case.get('error') in ('incomplete_log','setup_mismatch','insufficient_evidence'):
        return _base()|dict(status=case['error'],reason='profile_not_verified')
    if not isinstance(case,dict) or set(case)-{'report','plan','crisis','steps','parity'}:
        return _base()
    return classify(**case) if 'report' in case else _base()


def from_profile(profile, *, control=None):
    """Read an isolated session. An optional paired human baseline is never modified."""
    return _result(_load(profile,control))


def compare(cases):
    """Rank anonymous case indices in tiers. No displayed-power tie breaker."""
    cases = list(cases)
    rows = [dict(index=i,**_result(case)) for i,case in enumerate(cases)]
    result = dict(rows=rows, comparable=False, tiers=[], reason='insufficient_evidence',
                  causal_effect_proven=False, random_stream_identity_proven=False)
    if len(rows)<2 or any(r['status'] not in _RANK for r in rows):
        return result
    keys = {(c['plan']['params']['baseline'],c['plan']['params']['replicate'],
             c['plan']['stop'],c['plan']['params']['random']) for c in cases}
    if len(keys)!=1 or next(iter(keys))[-1]!='saved':
        return result|dict(reason='different_scenario')
    if len({c['report']['log_hash'] for c in cases})!=len(cases):
        return result|dict(reason='duplicate_log')
    tiers = {}
    for row in rows:
        key=(row['evidence'],_RANK[row['status']],row['player_hub_thresholds'])
        tiers.setdefault(key,[]).append(row['index'])
    return result|dict(comparable=True,tiers=[tiers[k] for k in sorted(tiers,reverse=True)],
                       reason='observations_only')


def compare_profiles(profiles, *, control=None):
    return compare(_load(path,control) for path in profiles)
