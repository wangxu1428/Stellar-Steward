"""Synthetic audit shapes using the actual lab crisis parser. No files or game."""
from copy import deepcopy
import json
import unittest

from lab import audit, program
from lab.crisis import parse_crisis
from lab.test_crisis import stream
from research import benchmark14 as bm


def case(stage='player', key='a', power=1, loss=None):
    """A synthetic protocol fixture, never a real result or an imported save."""
    smoke = stage=='smoke'
    stop = 60 if smoke else 18090
    template = 'smoke' if smoke else 'contingency'
    params = dict(baseline='c'*64, controller='passive' if smoke else 'native',
                  random='saved', replicate=0, months=stop//30)
    info = dict(version=program.VERSION,sha256=params['baseline'],ironman=False,
                multiplayer=None,player_count=1,date=program.date(0),galaxy=dict(program.CHALLENGE),
                additional_crisis_strength=1.0)
    dates = [*range(0,stop,360),stop]
    plan = dict(run_id='test',profile_hash='b'*64,program_version=1,params=params,template=template,
                start=0,stop=stop,baseline_info=info,checkpoint_dates=list(map(program.date,dates)))
    observed = stop if loss is None else (loss-1)//30*30
    if loss is not None:
        dates = [d for d in dates if d<loss]
    progress = [dict(tag='test',date=program.date(d),base_shipyard_slots=2,policy_active=False,
                     values=dict(num_researched_techs=d//360+20,days_passed=d)) for d in dates]
    marks = [dict(date=program.date(d),total=power,colonies=1,shipyard_base_slots=2,tech_count=d//360+20)
             for d in dates if d%3600==0 or d==dates[-1]]
    p = crisis = None
    if smoke or observed>=18000:
        text = stream(smoke=smoke,units=True,stock=power,contact=stage in ('engaged','partial','player','allied'))
        def event(day, code):
            nonlocal text
            text+='\nlog: SSTCR|1|test|'+('smoke' if smoke else 'challenge')+'|'+str(day)+'|'+code
        def month(day,ending=False):
            event(day,'MONTH|12|1|3|25')
            if ending:
                for tag in ('FLAGS_CHANGED','DEFEATED','SURVIVED'):
                    event(day,tag)
                if stage in ('player','allied'):
                    event(day,'FINAL_CREDIT')
            else:
                event(day,'FLAGS_OK')
                event(day,'ENEMY|1200000|9|106|26|55|1|0|1')
            event(day,'END')
        if smoke:
            month(30)
            month(60)
        else:
            if stage in ('engaged','player','partial','allied'):
                event(18002,'BATTLE_WON')
            if stage in ('other','allied'):
                event(18003,'OTHER_COMBAT')
            if stage in ('partial','player','allied'):
                for i in range(1,3 if stage=='partial' else 5):
                    event(18004+i,'BOMBARD|'+str(i)+'|PLAYER')
                    event(18004+i,'THRESHOLD|'+str(i)+'|PLAYER')
            if observed>=18030:month(18030)
            if observed>=18060:month(18060)
            if observed>=18090:
                closing=stage in ('player','other','allied')
                if closing:
                    event(18080,'FINAL_CORE')
                    event(18080,'FOURTH_HUB')
                    event(18082,'THRESHOLD|5|'+('OTHER' if stage=='other' else 'PLAYER'))
                month(18090,closing)
            if loss is not None:event(loss,'PLAYER_DESTROYED')
        crisis = parse_crisis(text,'test')
        p = audit._pressure(text,plan)
    report = dict(kind='game',run_id='test',build=program.VERSION,template=template,
                  baseline=params['baseline'],controller=params['controller'],random='saved',
                  profile_hash='b'*64,log_hash=key*64,pressure=p,milestones=marks,
                  attrition={} if loss is None else {'END_LOSS':1},
                  loss_date=None if loss is None else program.date(loss),last_date=program.date(observed),
                  observed=observed//30+1,active_difficulty_modifiers=[],unknown_difficulty_rows=0,
                  script_alerts=0,policy_flag=False,controller_verified=False,certified=False)
    pair = dict(baseline=params['baseline'],from_controller='passive',to_controller='native',
                to_log_hash=report['log_hash'],matched_input=True,
                first_two_difficulty=['no_observed_bonus_on_human_country','no_observed_bonus'],
                difficulty_summary={'no_observed_bonus_on_human_country':1,'no_observed_bonus':len(dates)})
    return dict(plan=plan, report=report, crisis=crisis, steps=progress, parity=pair)


class BenchmarkTests(unittest.TestCase):
    def check(self, data, status):
        row=bm.classify(**data)
        self.assertEqual(row['status'],status,row)
        self.assertEqual(row['won'],status=='player_clear')
        self.assertFalse(row['solo_verified'] or row['certified'])
        json.dumps(row,allow_nan=False)
        return row

    def test_outcomes(self):
        for stage,expected in [('smoke','calibration'),('quiet','no_encounter'),('engaged','engaged'),
                               ('partial','partial_hubs'),('other','other_clear'),('player','player_clear'),
                               ('allied','player_clear')]:
            with self.subTest(stage=stage):
                row=self.check(case(stage),expected)
                if stage=='allied':
                    self.assertTrue(row['others_engaged'])
                if stage=='partial':
                    self.assertEqual(row['player_hub_thresholds'],2)
        self.check(case('quiet',loss=17756),'pre_trigger_loss')
        self.check(case('engaged',loss=18062),'post_trigger_loss')

    def test_setup_and_synthetic_data(self):
        for key,bad in [('crises',10),('crisis_type','all'),('scaling','scaling_on'),
                        ('difficulty','admiral'),('technology',True),('difficulty_adjusted_ai_modifiers',1)]:
            x=case()
            x['plan']['baseline_info']['galaxy'][key]=bad
            self.check(x,'setup_mismatch')
        x=case()
        x['report']['kind']='synthetic'
        self.check(x,'insufficient_evidence')
        x=case()
        x['report']['pressure']['spawn_day']=0
        self.check(x,'setup_mismatch')
        x=case()
        x['plan']['baseline_info']['additional_crisis_strength']=2
        self.check(x,'setup_mismatch')
        x=case()
        x['crisis']['preflight']['checks']['ga']=False
        self.check(x,'setup_mismatch')

    def test_log_coverage(self):
        for mutate in (lambda x:x['report'].update(observed=600),
                       lambda x:x['report'].update(last_date=program.date(18060),observed=603),
                       lambda x:x['report']['pressure'].update(last_observation=18060),
                       lambda x:x['report']['pressure'].update(opening_complete=False),
                       lambda x:x['crisis']['samples'][1].update(units_complete=False),
                       lambda x:x['steps'].pop(5),
                       lambda x:x['crisis']['samples'].pop(2),
                       lambda x:x['report']['milestones'].pop(),
                       lambda x:x['report']['attrition'].update(END_LOSS=1)):
            x=case()
            mutate(x)
            self.check(x,'incomplete_log')
        x=case()
        x['report']['pressure']=None
        self.check(x,'incomplete_log')
        x=case('quiet',loss=17666)
        x['report']['attrition'].clear()
        self.check(x,'incomplete_log')
        x=case('engaged',loss=18062)
        x['report']['pressure']=None
        self.check(x,'incomplete_log')

    def test_victory_requires_all_credits_and_terminal_markers(self):
        for field in ('four_hubs_cleared_day','final_core_day','first_contact_day','defeated_day',
                      'crisis_ended','challenge_won','player_final_credit'):
            x=case()
            for d in (x['crisis'],x['report']['pressure']):
                d[field] = False if type(d[field]) is bool else None
            self.check(x,'insufficient_evidence')
        for flag in ('survived','final_credit','defeated'):
            x=case()
            x['crisis']['samples'][-1].pop(flag)
            self.check(x,'insufficient_evidence')
        for world in range(1,6):
            x=case()
            for d in (x['crisis'],x['report']['pressure']):
                d['player_threshold_worlds'].remove(world)
            x['crisis']['bombardments']=[a for a in x['crisis']['bombardments'] if a['world']!=world]
            self.check(x,'insufficient_evidence')
        x=case('other')
        x['crisis']['bombardments'].clear()
        self.check(x,'insufficient_evidence')
        x=case()
        x['crisis']['location_disclosed']=True
        self.check(x,'insufficient_evidence')
        x=case()
        x['crisis']['bombardments'][-1]['day']=18002
        self.check(x,'insufficient_evidence')

    def test_unknown_bonus_or_mismatched_control_is_never_a_pass(self):
        for mutate in (lambda x:x.pop('parity'),lambda x:x.pop('crisis'),lambda x:x.pop('steps'),
                       lambda x:x.pop('plan'),lambda x:x['report'].update(unknown_difficulty_rows=1),
                       lambda x:x['report'].update(script_alerts=1),lambda x:x['parity'].pop('to_log_hash'),
                       lambda x:x['parity'].update(to_log_hash='d'*64),
                       lambda x:x['parity'].update(from_controller='native'),
                       lambda x:x['parity'].update(first_two_difficulty=['unknown','no_observed_bonus']),
                       lambda x:x['parity']['difficulty_summary'].update(unknown=1),
                       lambda x:x['parity']['difficulty_summary'].update(no_observed_bonus=1)):
            x=case()
            mutate(x)
            self.check(x,'insufficient_evidence')
        x=case()
        x['report']['active_difficulty_modifiers']=['grant']
        self.check(x,'setup_mismatch')

    def test_no_power_ranking_no_identity(self):
        low=case('player','a',power=1)
        high=case('quiet','b',power=99999999)
        same=case('player','d',power=700000)
        high['report']['private']='C:/not-for-output/player'
        result=bm.compare([low,high,same])
        self.assertEqual(result['tiers'],[[0,2],[1]])
        self.assertFalse(result['causal_effect_proven'])
        encoded=json.dumps(result,allow_nan=False)
        for key in ('not-for-output','test','log_hash','run_id','native','passive','a'*64):
            self.assertNotIn(key,encoded)
        self.assertEqual(bm.compare([low,low])['tiers'],[])
        self.assertEqual(bm.compare([])['tiers'],[])
        self.assertFalse(bm.compare([low,case('smoke')])['comparable'])

    def test_replicate_and_stream_must_match(self):
        left=case('quiet','a')
        right=case('engaged','b')
        self.assertEqual(bm.compare([left,right])['tiers'],[[1],[0]])
        for mutate in (lambda x:x['plan']['params'].update(replicate=1),
                       lambda x:(x['plan']['params'].update(random='fresh'),x['report'].update(random='fresh')),
                       lambda x:(x['plan']['params'].update(baseline='e'*64),
                                 x['report'].update(baseline='e'*64),
                                 x['plan']['baseline_info'].update(sha256='e'*64))):
            other=deepcopy(right)
            mutate(other)
            self.assertFalse(bm.compare([left,other])['comparable'])

    def test_invalid_and_mixed_streams(self):
        for mutate in (lambda x:x['report']['milestones'][-1].update(total=float('nan')),
                       lambda x:x['steps'][10].update(tag='wrong'),
                       lambda x:x['crisis'].update(run_id='wrong'),
                       lambda x:x['report']['pressure'].update(first_contact_day=17999),
                       lambda x:x['report']['pressure'].update(country_wins=99),
                       lambda x:x['report']['pressure'].update(player_destroyed_day=18089),
                       lambda x:x['report']['milestones'][-1].update(colonies=0)):
            x=case()
            mutate(x)
            self.check(x,'insufficient_evidence')
        self.assertFalse(bm.classify(None)['won'])


if __name__=='__main__':
    unittest.main()
