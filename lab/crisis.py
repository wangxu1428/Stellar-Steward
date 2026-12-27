"""Isolated single-player Contingency stress harness. This mod CHANGES a test game.

No launcher, profile, save or game access. Install only in a disposable profile.
Console commands: event sstcr.2 preflight, event sstcr.1 start, event sstcr.3 snapshot.
"""
from pathlib import Path
import argparse
import math
import re

MOD_KEY='stellar_steward_crisis'
START_COMMAND='event sstcr.1'
CHECK_COMMAND='event sstcr.2'
SAMPLE_COMMAND='event sstcr.3'
_HEADER='# SSTCR standalone destructive test scenario\n'
_MODES={'smoke':0,'challenge':18000}
_ARMED='has_global_flag = sstcr_armed'
_HUMAN='is_multiplayer = no is_ai = no is_country_type = default'
_PLAYER=_HUMAN+' has_country_flag = sstcr_contender'
_MOBILE='is_mobile = yes is_ship_class = shipclass_military'
_TYPES={'big':'large_ship_ai','small':'small_ship_ai','core':'core_ai','final':'final_core_ai'}


def _run_id(run):
    if not isinstance(run,str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',run):
        raise ValueError('Invalid crisis run_id')


def _numeric_scopes():
    values={k:'base = 0 add = trigger:'+t for k,t in
            [('day','days_passed'),('power','fleet_power'),('ships','num_ships'),('fleets','num_fleets')]}
    def count(tag,params):
        return 'base = 0 complex_trigger_modifier = { trigger = '+tag+' parameters = { '+params+' } mode = add }'
    values['scale']=count('check_galaxy_setup_value','setting = crisis_strength_scale')
    for k,size in _TYPES.items():
        values[k]=count('count_owned_ship','limit = { is_ship_size = '+size+' }')
    values['hubs']=count('count_owned_planet','limit = { is_planet_class = pc_ai NOT = { has_planet_flag = machine_lair } }')
    defs='\n'.join('sstcr_'+k+' = { '+v+' }' for k,v in values.items())
    loc='\n'.join('defined_text = { name = GetSstcr'+k+' value = value:sstcr_'+k+' }' for k in values)
    return defs,loc


def _program(run_id,mode,automatic):
    day=_MODES[mode]
    events=['namespace = sstcr']
    hooks={}
    def log(tag,*keys):
        return 'log = "SSTCR|1|'+run_id+'|'+mode+'|[This.GetSstcrday]|'+tag+''.join('|[This.GetSstcr'+k+']' for k in keys)+'"'
    def branch(test,yes,no=''):
        return 'if = { limit = { '+test+' } '+yes+' }'+(' else = { '+no+' }' if no else '')
    def event(n,body,trigger=_HUMAN,hook=None,scope='country'):
        events.append(scope+'_event = {\n    id = sstcr.'+str(n)+
           '\n    hide_window = yes\n    is_triggered_only = yes\n    trigger = { '+trigger+
           ' }\n    immediate = {\n        '+body.replace('\n','\n        ')+'\n    }\n}')
        if hook:hooks.setdefault(hook,[]).append('sstcr.'+str(n))
    checks=[
        ('player',_HUMAN),
        ('ga','is_difficulty = 6'),
        ('scale','check_galaxy_setup_value = { setting = crisis_strength_scale value = 25 }'),
        ('type','is_crises_allowed = yes allowed_crisis_type = contingency NOT = { allowed_crisis_type = all }'),
        ('fresh','NOR = { has_global_flag = ai_invasion_happened has_global_flag = galactic_crisis_happened '
                 'has_global_flag = ai_invasion_defeated has_global_flag = sstcr_armed any_country = { is_country_type = ai_empire } }'),
        ('signal','any_country = { is_country_type = default is_machine_empire = no }'),
        ('scope','any_country = { is_country_type = global_event }'),
    ]
    checks.extend(('hub'+str(i),'count_galaxy_planet = { count = 1 limit = { has_planet_flag = machine_world_'+str(i)+' } }')
                  for i in range(1,5))
    preflight=[log('CHECK','power','fleets','ships','scale')]
    preflight.extend(branch(condition,log('PASS|'+tag),log('FAIL|'+tag)) for tag,condition in checks)
    # No pre-spawn location, distance or proximity oracle. Only verify counts.
    preflight.append(log('CHECK_END'))
    event(2,'\n'.join(preflight))
    # Bypass the natural trigger dice and .2005's narrative event schedule.
    # Native .2022 applies Ghost Signal, .2024 dispatches .2025 through .2028.
    # Do not call .2000 (test event with a delayed first hub), .2005 (delayed
    # duplicate chain), .2025 directly, or any ship creation / multiplier effect.
    start=[log('BEGIN','power','fleets','ships','scale'),
           'set_country_flag = sstcr_contender',
           branch('NOT = { has_country_flag = with_great_power_achievement }',log('CLEAN_CREDIT')),
           'set_variable = { which = sstcr_index value = 0 }',
           'every_owned_fleet = { limit = { '+_MOBILE+' fleet_power > 0 is_owned_by = prev '
           'has_ship_owner_type = country is_alliance_fleet = no } '
           'owner = { change_variable = { which = sstcr_index value = 1 } } '+
           log('PLAYER_FLEET','power','ships')[:-1]+'|[This.Owner.sstcr_index]" }',
           'clear_variable = sstcr_index',
           'set_global_flag = sstcr_armed',
           'set_global_flag = ai_invasion_happened','set_global_flag = ai_ghost_signal',
           'set_global_flag = galactic_crisis_happened',
           'every_country = { limit = { is_country_type = default } country_event = { id = crisis.2022 } }',
           'random_country = { limit = { is_country_type = global_event } country_event = { id = crisis.2024 } }',
           'country_event = { id = sstcr.3 }','country_event = { id = sstcr.4 days = 1 }',
           'country_event = { id = sstcr.3 days = 161 }']
    valid='days_passed = '+str(day)+' '+' '.join(t for _,t in checks)
    event(1,'country_event = { id = sstcr.2 }\n'+branch(valid,'\n'.join(start),log('BLOCKED')))
    if automatic:
        appointment='country_event = { id = sstcr.1'+(' days = 18000' if day else '')+' }'
        event(5,appointment,hook='on_game_start_country')
    flags=['ai_invasion_happened','galactic_crisis_happened','ai_ghost_signal','ghost_signal_5_flag','ai_invasion_ongoing']
    def fleet_reading(category):
        # Read the fleet's own numbers here. Scoping back to owner would repeat
        # the *entire* crisis strength once for every fleet, including stations.
        return ('owner = { change_variable = { which = sstcr_index value = 1 } } '+
                log('UNIT|'+category,'power','ships','big','small','core','final')[:-1]+
                '|[This.Owner.sstcr_index]"')
    fleet_report='set_variable = { which = sstcr_index value = 0 } every_owned_fleet = { '+branch(_MOBILE,fleet_reading('MOBILE'),
        branch('is_ship_class = shipclass_starbase',fleet_reading('STARBASE'),
        branch('is_ship_class = shipclass_military_station',fleet_reading('FIXED'),
               fleet_reading('OTHER'))))+' } clear_variable = sstcr_index'
    all_hubs='is_variable_set = machine_worlds_destroyed check_variable = { which = machine_worlds_destroyed value = 4 }'
    finish=' '.join([log('DEFEATED'),branch('num_owned_planets > 0',log('SURVIVED')),
        branch('has_country_flag = with_great_power_achievement',log('FINAL_CREDIT'))])
    def sample(code):
        return '\n'.join([
            log(code,'power','fleets','ships','scale'),
            branch(' '.join('has_global_flag = '+k for k in flags),log('FLAGS_OK'),log('FLAGS_CHANGED')),
            'every_country = { limit = { is_country_type = ai_empire } '+
            log('ENEMY','power','fleets','ships','big','small','core','final','hubs')+' '+fleet_report+
            ' '+branch(all_hubs,log('HUBS_CLEARED'))+' }',
            branch('has_global_flag = ai_invasion_defeated NOT = { has_global_flag = ai_invasion_ongoing } '
                   'NOT = { any_country = { is_country_type = ai_empire } }',finish),
            log('END')])
    for n,tag,hook in [(3,'SAMPLE',None),(4,'DAY1',None),(6,'MONTH','on_monthly_pulse_country')]:
        event(n,sample(tag),_PLAYER+' '+_ARMED,hook)
    # This hook has fleet and ship scopes, unlike country-level battle hooks.
    event(7,'set_global_flag = sstcr_spawn_seen\n'+log('FIRST_SHIP'),
          _ARMED+' NOT = { has_global_flag = sstcr_spawn_seen } owner = { is_country_type = ai_empire } '
          'from = { OR = { is_ship_size = large_ship_ai is_ship_size = small_ship_ai } }',
          'on_ship_enter_fleet','fleet')
    # on_entering_battle: owners this/from, participating fleets fromfrom/
    # fromfromfrom. A station-only clash does not satisfy the mobile fleet test.
    player=_PLAYER+' from = { is_country_type = ai_empire }'
    enemy='is_country_type = ai_empire from = { '+_PLAYER+' }'
    pair=_ARMED+' OR = { AND = { '+player+' } AND = { '+enemy+' } }'
    event(8,log('CONTACT'),_ARMED+' OR = { AND = { '+player+' fromfrom = { '+_MOBILE+' } } '
          'AND = { '+enemy+' fromfromfrom = { '+_MOBILE+' } } }','on_entering_battle')
    event(9,branch(player,log('BATTLE_WON'),log('BATTLE_LOST')),pair,'on_space_battle_over')
    # Native .2035 is called on the fourth hub's destruction. This captures its
    # final core even when a player destroys it between two monthly snapshots.
    event(10,log('FINAL_CORE')+' owner = { '+branch(all_hubs,log('FOURTH_HUB'))+' }',
          _ARMED+' owner = { is_country_type = ai_empire } from = { is_ship_size = final_core_ai }',
          'on_ship_enter_fleet','fleet')
    event(11,log('PLAYER_DESTROYED'),_ARMED+' has_country_flag = sstcr_contender','on_country_destroyed')
    event(12,'set_global_flag = sstcr_other_combat '+log('OTHER_COMBAT'),
          _ARMED+' NOT = { has_global_flag = sstcr_other_combat } OR = { '
          'AND = { is_country_type = ai_empire from = { NOT = { has_country_flag = sstcr_contender } } } '
          'AND = { NOT = { has_country_flag = sstcr_contender } from = { is_country_type = ai_empire } } }',
          'on_entering_battle')
    # Daily bombardment is contribution evidence, not automatically kill credit.
    # Never infer exclusive ownership when another attacker or an alternate
    # destruction mechanism (e.g. a planet killer) may have contributed.
    observe=[]
    for i,key in enumerate(['machine_world_1','machine_world_2','machine_world_3','machine_world_4','machine_lair'],1):
        def bombing(side):
            flag='sstcr_bomb_'+side.lower()+str(i)
            return branch('NOT = { has_global_flag = '+flag+' }',
                          'set_global_flag = '+flag+' '+log(f'BOMBARD|{i}|{side}'))+' '+branch(
                'OR = { planet_devastation >= 50 is_planet_class = pc_broken }',log(f'THRESHOLD|{i}|{side}'))
        observe.append(branch('has_planet_flag = '+key,branch('from = { '+_PLAYER+' }',bombing('PLAYER'),bombing('OTHER'))))
    event(13,'\n'.join(observe),_ARMED+' OR = { is_planet_class = pc_ai is_planet_class = pc_broken }',
          'on_planet_bombarded','carrier')
    return '\n\n'.join(events),'\n'.join(k+' = { events = { '+' '.join(ids)+' } }' for k,ids in hooks.items())


def build_crisis(dest:Path,*,run_id='lab',automatic=False,smoke=False)->Path:
    """Generate in a disposable mod directory. By default only a console command can start it."""
    _run_id(run_id)
    mode='smoke' if smoke else 'challenge'
    dest=Path(dest)
    folder=dest/MOD_KEY
    desc=('version="1.0.0"\nname="Stellar Steward Contingency Lab ['+mode+
          ']"\nsupported_version="4.6.*"')
    values,loc=_numeric_scopes()
    events,hooks=_program(run_id,mode,automatic)
    files={folder/'descriptor.mod':desc,folder/'common/script_values/sstcr_values.txt':values,
           folder/'common/scripted_loc/sstcr_numbers.txt':loc,folder/'events/sstcr_events.txt':events,
           folder/'common/on_actions/sstcr_actions.txt':hooks,dest/(MOD_KEY+'.mod'):desc+'\npath="mod/'+MOD_KEY+'"'}
    for path in files:
        if not path.resolve().is_relative_to(dest.resolve()) or path.is_symlink():
            raise ValueError('Unexpected test mod path')
        if path.exists() and not path.read_text('utf-8').startswith(_HEADER):
            raise FileExistsError(f'Unrelated file at {path}')
    for path,content in files.items():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(_HEADER+content+'\n',encoding='utf-8',newline='\n')
    return folder


def _num(token,integer=False):
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',token):raise ValueError('Unrendered or invalid crisis number')
    value=float(token)
    if not math.isfinite(value) or (integer and not value.is_integer()):raise ValueError('Invalid crisis counter')
    return int(value) if integer else value


def parse_crisis(text:str,run_id:str)->dict:
    """Separate deployment, first mobile contact, battle outcomes and campaign resolution."""
    _run_id(run_id)
    mode=None
    last=-1
    begin=None
    sample=None
    first_ship=None
    contact=None
    defeated=None
    blocked=False
    near=None
    checked=False
    location_disclosed=False
    clean_credit=False
    player_lost=None
    final_core=None
    fourth_hub=None
    outside_battle=False
    contributions=[]
    preflight={}
    fleet_list=[]
    samples=[]
    battles=[]
    metrics=('power','fleets','ships','scale')
    enemy_keys=('power','fleets','ships','big','small','core','final','hubs')
    checks={'player','ga','scale','type','fresh','signal','scope','hub1','hub2','hub3','hub4'}
    arity={k:0 for k in ('NEAR','REMOTE','FIRST_SHIP','CONTACT','BATTLE_WON','BATTLE_LOST',
                        'CHECK_END','CLEAN_CREDIT','SURVIVED','FINAL_CREDIT','PLAYER_DESTROYED',
                        'OTHER_COMBAT','FINAL_CORE','FOURTH_HUB','HUBS_CLEARED',
                        'BLOCKED','DEFEATED','FLAGS_OK','FLAGS_CHANGED','END')}
    arity.update({k:4 for k in ('CHECK','BEGIN','SAMPLE','DAY1','MONTH')})
    arity.update(PASS=1,FAIL=1,LOCAL=2,DISTANT=2,PLAYER_FLEET=2,ENEMY=8,UNIT=7,BOMBARD=2,THRESHOLD=2)
    for n,line in enumerate(text.splitlines(),1):
        if 'SSTCR|' not in line:continue
        data=line.split('SSTCR|',1)[1].strip().split('|')
        if line.count('SSTCR|')!=1 or len(data)<5 or data[:2]!=['1',run_id] or data[2] not in _MODES:
            raise ValueError(f'Wrong crisis stream at line {n}')
        if mode and mode!=data[2]:raise ValueError('Mixed smoke and challenge samples')
        mode=data[2]
        day,code,args=_num(data[3],True),data[4],data[5:]
        # Mark duplicate readings with a local, one-frame index. The engine
        # suppresses identical consecutive log strings on some builds.
        if code in ('UNIT','PLAYER_FLEET') and len(args)==arity[code]+1:
            order=_num(args.pop(),True)
            rows=fleet_list if code=='PLAYER_FLEET' else (sample or {}).get('units',[])
            if order!=len(rows)+1:raise ValueError('Missing or repeated fleet ordinal')
        if day<last or len(args)!=arity.get(code,-1):raise ValueError(f'Invalid crisis event at line {n}')
        last=day
        if begin is None and code not in ('CHECK','PASS','FAIL','NEAR','REMOTE','CHECK_END','BLOCKED','BEGIN'):
            raise ValueError('Missing launch before crisis evidence')
        if defeated is not None and code in ('FIRST_SHIP','CONTACT','FINAL_CORE','FOURTH_HUB','ENEMY','HUBS_CLEARED'):
            raise ValueError('Late combat or spawn evidence after defeat')
        if sample is not None and (day!=sample['day'] or code not in ('FLAGS_OK','FLAGS_CHANGED','ENEMY','UNIT',
                                        'HUBS_CLEARED','DEFEATED','SURVIVED','FINAL_CREDIT','END')):
            raise ValueError('Interrupted crisis sample')
        def reading(keys):
            return {k:_num(x,k not in ('power','scale')) for k,x in zip(keys,args)}
        if code=='CHECK':
            if begin or (preflight and not checked):raise ValueError('Interrupted or late preflight')
            preflight=dict(day=day,checks={},**reading(metrics))
            near=None
            checked=False
        elif code in ('PASS','FAIL'):
            if preflight.get('day')!=day or args[0] not in checks or args[0] in preflight['checks']:
                raise ValueError('Malformed preflight')
            preflight['checks'][args[0]]=code=='PASS'
        elif code in ('NEAR','REMOTE','CHECK_END'):
            if checked or preflight.get('day')!=day or set(preflight['checks'])!=checks:raise ValueError('Incomplete preflight')
            checked=True
            if code!='CHECK_END':
                near=code=='NEAR'
                location_disclosed=True
        elif code=='BLOCKED':
            blocked=True
        elif code=='BEGIN':
            if (begin or day!=_MODES[mode] or _num(args[3])!=25 or preflight.get('scale')!=25 or
                    preflight.get('day')!=day or not checked or not all(preflight['checks'].values())):
                raise ValueError('Unverified or duplicate crisis launch')
            begin=dict(day=day,**reading(metrics))
        elif code=='CLEAN_CREDIT':
            if not begin or day!=begin['day'] or clean_credit or samples:raise ValueError('Invalid credit baseline')
            clean_credit=True
        elif code in ('LOCAL','DISTANT','PLAYER_FLEET'):
            if not begin or begin['day']!=day or samples:raise ValueError('Out-of-phase fleet snapshot')
            if code!='PLAYER_FLEET':location_disclosed=True
            fleet_list.append(dict(local=code=='LOCAL',**reading(('power','ships'))))
        elif code=='FIRST_SHIP':
            if first_ship is not None:raise ValueError('Duplicate first ship')
            first_ship=day
        elif code=='CONTACT':
            if contact is None:contact=day
        elif code in ('BATTLE_WON','BATTLE_LOST'):
            # Country-level outcome. No fleet identity is available on this hook.
            battles.append(dict(day=day,won=code=='BATTLE_WON',mobile_confirmed=False))
        elif code=='FINAL_CORE':
            if final_core is None:final_core=day
        elif code=='FOURTH_HUB':
            if final_core!=day:raise ValueError('Unpaired final spawn')
            fourth_hub=day
        elif code=='OTHER_COMBAT':
            outside_battle=True
        elif code=='PLAYER_DESTROYED':
            player_lost=day
        elif code in ('BOMBARD','THRESHOLD'):
            if args[0] not in ('1','2','3','4','5') or args[1] not in ('PLAYER','OTHER'):
                raise ValueError('Unrecognized bombardment credit')
            contributions.append(dict(day=day,world=int(args[0]),side=args[1],phase=code))
        elif code in ('SAMPLE','DAY1','MONTH'):
            if code=='DAY1' and (day!=_MODES[mode]+1 or any(s['phase']=='DAY1' for s in samples)):
                raise ValueError('Wrong or repeated next-day timestamp')
            sample=dict(day=day,phase=code,units=[],**reading(metrics))
        elif sample is None:
            raise ValueError('Orphan crisis event')
        elif code in ('FLAGS_OK','FLAGS_CHANGED'):
            if 'flags_ok' in sample:raise ValueError('Duplicate flag state')
            sample['flags_ok']=code=='FLAGS_OK'
        elif code=='ENEMY':
            if 'enemy' in sample or 'defeated' in sample or 'flags_ok' not in sample:raise ValueError('Ambiguous crisis empire')
            sample['enemy']=reading(enemy_keys)
        elif code=='UNIT':
            if 'enemy' not in sample or args[0] not in ('MOBILE','STARBASE','FIXED','OTHER'):
                raise ValueError('Unknown or orphan fleet reading')
            unit=dict(kind=args[0],power=_num(args[1]),
                      **dict(zip(('ships','big','small','core','final'),(_num(x,True) for x in args[2:]))))
            if sum(unit[x] for x in _TYPES)>unit['ships']:raise ValueError('Incorrect hull count')
            sample['units'].append(unit)
        elif code=='HUBS_CLEARED':
            if 'enemy' not in sample or sample['enemy']['hubs']!=0:raise ValueError('Incomplete hub evidence')
            if fourth_hub is None:fourth_hub=day
            if sample['enemy']['final'] and final_core is None:final_core=day
        elif code=='DEFEATED':
            if 'enemy' in sample or 'defeated' in sample or sample.get('flags_ok') is not False:
                raise ValueError('Conflicting campaign flags')
            sample['defeated']=True
            if defeated is None:defeated=day
        elif code in ('SURVIVED','FINAL_CREDIT'):
            if not sample.get('defeated') or code.lower() in sample:raise ValueError('Invalid player outcome')
            sample[code.lower()]=True
        elif code=='END':
            if 'flags_ok' not in sample:raise ValueError('Missing flags')
            if sample['units']:
                for key in _TYPES:
                    if sum(u[key] for u in sample['units'])>sample['enemy'][key]:
                        raise ValueError('Duplicate or inconsistent ship readings')
                sample['mobile_power']=sum(u['power'] for u in sample['units'] if u['kind']=='MOBILE')
                sample['starbase_power']=sum(u['power'] for u in sample['units'] if u['kind']=='STARBASE')
                sample['units_complete']=(len(sample['units'])==sample['enemy']['fleets'] and
                        all(sum(u[key] for u in sample['units'])==sample['enemy'][key] for key in _TYPES))
            samples.append(sample)
            sample=None
    if not mode or sample or (preflight and not checked):raise ValueError('Empty or truncated crisis stream')
    if not begin and not preflight and not samples:raise ValueError('Missing crisis context')
    total=sum(x['power'] for x in fleet_list)
    local=sum(x['power'] for x in fleet_list if x['local'])
    first_seen=next((s['day'] for s in samples if s.get('enemy',{}).get('big',0)>0),None)
    spawn=first_ship if first_ship is not None else first_seen
    target=_MODES[mode]
    def verified(s,require_power=True):
        e=s.get('enemy',{})
        return (s['flags_ok'] and s['scale']==25 and e.get('hubs',0)==1 and e['core']==1
                and e['fleets']>0 and (not require_power or e['power']>0) and e['final']==0
                and (e['big'],e['small'])==(26,55) and e['ships']>=82)
    day1=any(s['phase']=='DAY1' and verified(s) for s in samples)
    # Native fleet_power is zero on the creation tick even with all ships present.
    initial=next((s['enemy'] for s in samples if s['day']==target and verified(s,False)),None)
    complete_wave=bool(initial and (initial['big'],initial['small'])==(26,55))
    real=mode=='challenge' and begin is not None and not blocked and not location_disclosed
    ready=bool(real and spawn==target and day1 and complete_wave)
    survived=any(s.get('survived') for s in samples) and player_lost is None
    credit=clean_credit and any(s.get('final_credit') and s.get('survived') for s in samples)
    cleared=bool(defeated is not None and final_core is not None and fourth_hub is not None
                 and target<final_core<=defeated and target<fourth_hub<=defeated)
    fought=bool(contact is not None and contact>=target and (defeated is None or contact<=defeated))
    won=bool(ready and cleared and survived and fought and credit)
    others=outside_battle or any(c['side']=='OTHER' for c in contributions)
    player_hits=sorted({c['world'] for c in contributions if c['side']=='PLAYER' and c['phase']=='THRESHOLD'})
    return dict(run_id=run_id,mode=mode,preflight=preflight,near=near,blocked=blocked,begin=begin,
                mobile_power=total,local_power=local,first_ship_day=first_ship,first_seen_day=first_seen,
                spawn_day=spawn,first_contact_day=contact,day1_verified=day1,
                initial_wave_verified=complete_wave,battles=battles,samples=samples,defeated_day=defeated,
                contact_on_target=bool(real and contact==target),
                location_disclosed=location_disclosed,challenge_ready=ready,campaign_won=won,challenge_won=won,
                final_core_day=final_core,four_hubs_cleared_day=fourth_hub,crisis_ended=cleared,
                survived=survived,player_destroyed_day=player_lost,player_final_credit=credit,
                bombardments=contributions,player_threshold_worlds=player_hits,others_engaged=others,
                # Even all five thresholds cannot exclude assistance, gifts or
                # alternate destruction hooks. A campaign win is not a solo claim.
                solo_verified=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('dest',type=Path)
    p.add_argument('--run-id',default='lab')
    p.add_argument('--smoke',action='store_true',help='Only for disposable 2200.01.01 tests, never a challenge pass')
    p.add_argument('--automatic',action='store_true',help='Arm from a new game. Default is manual.')
    print(build_crisis(**vars(p.parse_args())))
