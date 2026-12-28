"""Compile a bounded data-only job to private Stellaris 4.6.2 user files.

The six economic templates label pre-staged single-player scenarios. They never
place market orders, move population or edit the baseline. 'smoke' and
'contingency' are the only templates that intentionally start the crisis.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import re
import shutil
import stat

from . import advisor, attrition, civil, crisis, doctrine, fleet, observer, parity, progress
from .queueing import TEMPLATES
from .saveinfo import inspect_save

VERSION='4.6.2'
CHALLENGE={'difficulty':'grand_admiral','crises':25.0,'crisis_type':'contingency',
           'scaling':'scaling_off','technology':1.0,'traditions':1.0,
           'technology_difficulty_scale':'scaling_normal',
           'naval_capacity_mult':1.0,'command_limit_galaxy_mult':1.0,
           'logistics_fleet_upkeep_costs':1.0,'logistics_planet_deficit_costs':1.0,
           'habitability':1.0,'growth_scale':0.25,'logistic_ceiling_v2':5.0,
           'resource_abundance':2.0,'difficulty_adjusted_ai_modifiers':False}
CRISIS_DAY=50*360
_ID=re.compile('[a-z][a-z0-9_]{0,39}')
_ACTIVE=('steward','sprint',*doctrine.BRANCHES)
_SPRINT=('sprint','sprint_reference')
_TRIALS=('rule18','gpu18')
_CONTROLLERS=('passive','native','advisor','reference','sprint_reference',*_ACTIVE,*_TRIALS)
# A worker never accepts command text, file paths, mod names or a remote URL.
_REQUIRED={'baseline','months','controller','replicate','random'}

def day(date: str) -> int:
    if not isinstance(date,str) or not re.fullmatch(r'[0-9]{4}\.[0-9]{2}\.[0-9]{2}',date):
        raise ValueError('Expected YYYY.MM.DD')
    y,m,d=map(int,date.split('.'))
    if not (2200<=y<=9900 and 1<=m<=12 and 1<=d<=30):
        raise ValueError('Invalid Stellaris date')
    return 360*(y-2200)+30*(m-1)+d-1

def date(offset:int) -> str:
    if type(offset) is not int or not 0<=offset<360*(9999-2200):
        raise ValueError('Invalid Stellaris day')
    y,t=divmod(offset,360)
    m,d=divmod(t,30)
    return f'{2200+y}.{m+1:02}.{d+1:02}'

def check_job(template,params):
    if type(template) is not str or template not in TEMPLATES:
        raise ValueError('Unsupported job')
    if type(params) is not dict or set(params)!=_REQUIRED:
        raise ValueError('Unexpected or missing parameters')
    b=params['baseline']
    if not isinstance(b,str) or not re.fullmatch('[0-9a-f]{64}',b):
        raise ValueError('Select an installed baseline by SHA-256')
    for key,lo,hi in [('months',2,2400),('replicate',0,99999)]:
        if type(params[key]) is not int or not lo<=params[key]<=hi:
            raise ValueError('Invalid '+key)
    if params['controller'] not in _CONTROLLERS or params['random'] not in ('saved','fresh'):
        raise ValueError('Unsupported controller or random stream')
    if template=='smoke' and (params['controller']!='passive' or params['months']>12):
        raise ValueError('Smoke is a short passive test')
    if template in ('orders','sensors','panel') and (params['months']>12 or params['controller'] not in ('native','passive')):
        raise ValueError('Daily order trace requires a passive or native run of at most one year')
    if template=='campaign' and (params['months'] not in (120,240) or params['controller'] not in ('native',*_TRIALS) or params['random']!='saved'):
        raise ValueError('Require ten or twenty years and a supported campaign controller')
    if template not in ('decade','campaign') and params['controller'] in _TRIALS:
        raise ValueError('Economic trials require decade')
    if template=='decade' and (params['months']!=120 or params['controller'] not in ('native',*_TRIALS) or params['random']!='saved'):
        raise ValueError('Decade requires 120 months of saved randomness and an approved arm')
    if template=='contingency' and params['months']<=600:
        raise ValueError('Allow post-trigger observation after month 600')

def validators():
    return {key:lambda data,k=key:check_job(k,data) for key in TEMPLATES}

def check_input(info:dict,template:str,params:dict):
    check_job(template,params)
    if info['version']!=VERSION or info['sha256']!=params['baseline']:
        raise ValueError('Installed baseline changed or unsupported version')
    if info['ironman'] is not False or info['multiplayer'] is True or info['player_count']!=1:
        raise ValueError('Only an independently prepared, single-player non-Ironman lab baseline is accepted')
    if template in ('smoke','contingency'):
        if day(info['date'])!=0:raise ValueError('Start a full challenge from day zero')
        wrong=[k for k,v in CHALLENGE.items() if info['galaxy'].get(k)!=v]
        if info.get('additional_crisis_strength')!=1:wrong+=['additional_crisis_strength']
        if wrong:raise ValueError('Challenge setup missing or mismatched: '+', '.join(wrong))
    start=day(info['date'])
    stop=start-start%30+params['months']*30
    return start,stop

def _write(path:Path,text:str):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf8',newline='\n') as file:file.write(text.rstrip()+'\n')

def _schedule(start,stop,template,controller,*,monthly=False):
    """Don't run fast_forward *inside* a date callback: it can reenter it."""
    opening = date(start)
    rows=[f'{opening} = "event sstlab.2"']
    if monthly:
        rows.insert(0, f'{opening} = "game_speed 5"')
    if template in ('orders','sensors'):
        rows.extend(f'{date(t)} = "event sstord.1"' for t in range(start,stop+1))
    if controller not in ('passive','advisor'):
        rows.extend((f'{opening} = "human_ai"', f'{opening} = "ai_ignore_was_human"'))
    # Milestones are measured at the same dates in each branch. Combine
    # pre-combat and activation inside one event instead of depending on the
    # execution order of several commands dated 2250.01.01.
    checkpoints={start,stop}
    checkpoints.update(range(start-start%360+360,stop,360))
    if start+1<stop:rows.append(f'{date(start+1)} = "event sstlab.5"')
    for when in sorted(checkpoints-{start}):
        n=4 if when==stop else 3
        rows.append(f'{date(when)} = "event sstlab.{n}"')
    rows+= [f'{date(stop)} = "save sstlab_final"',f'{date(stop+1)} = "game_paused true"']
    return '\n'.join(rows),sorted(checkpoints)

def _events(tag,template,controller,*,census=False):
    entry='SSTLAB|1|'+tag+'|'
    def log(field):return 'log = "'+entry+field+'|[GetDate]"'
    def event(n,body):
        return f"""country_event = {{
    id = sstlab.{n}
    is_triggered_only = yes
    hide_window = yes
    trigger = {{ is_multiplayer = no is_ironman = no has_country_flag = sstlab_observed }}
    immediate = {{
        {body}
    }}
}}"""
    output=['namespace = sstlab',f"""event = {{
    id = sstlab.1
    is_triggered_only = yes
    hide_window = yes
    immediate = {{
        every_country = {{
            limit = {{ is_multiplayer = no is_ai = no is_ironman = no is_country_type = default }}
            set_country_flag = sstlab_observed
            {'set_country_flag = sstlab_policy' if controller in _ACTIVE else ''}
            {'set_country_flag = sstlab_sprint' if controller=='sprint' else ''}
            {'set_country_flag = sstlab_doctrine' if controller in doctrine.BRANCHES else ''}
            {log('READY')}
        }}
    }}
}}"""]
    trial=doctrine.doctrine_effect(tag,controller) if controller in doctrine.BRANCHES else ''
    measure='\n'.join([fleet.measurement_effect(tag),parity.parity_effect(tag),trial,progress.progress_effect(tag)])
    if controller in _SPRINT:
        flag='has_country_flag = sstlab_sprint'
        if controller=='sprint_reference':flag='NOT = { '+flag+' }'
        measure+='\nif = { limit = { '+flag+' } log = "SST_ARM|'+tag+'|'+controller+'|[GetDate]" }'
    if controller=='advisor':measure+='\n'+advisor.advisor_effect()
    if census:
        from .technology import technology_effect
        measure+='\n'+technology_effect(tag)
    op='country_event = { id = sstobs.1 }\n'+measure+'\n'+log('OPEN')
    if template=='smoke':op+='\ncountry_event = { id = sstcr.1 }'
    output.append(event(2,op))
    report=measure+'\n'+log('MEASURE')
    if template=='contingency':
        report+='\nif = { limit = { days_passed = 18000 } country_event = { id = sstcr.1 } }'
    output.append(event(3,report))
    output.append(event(4,measure+'\n'+log('END')))
    output.append(event(5,parity.parity_effect(tag)+'\n'+log('CONTROL')))
    return '\n\n'.join(output)

def _copy_steward(source,mods):
    """Copy only a trusted local player build into this disposable profile."""
    if source is None:raise ValueError('A local Steward build is required')
    root=Path(source).resolve(strict=True)
    if root.name!='stellar_steward' or not (root/'descriptor.mod').is_file():
        raise ValueError('Expected stellar_steward/descriptor.mod')
    dest=mods/'stellar_steward'
    for file in sorted(root.rglob('*')):
        if file.is_symlink() or not file.resolve().is_relative_to(root):
            raise ValueError('Linked mod content')
        if not file.is_file() or file.suffix not in ('.txt','.yml','.mod','.gui','.gfx','.dds'):continue
        out=dest/file.relative_to(root)
        out.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(file,out)
    _write(mods/'stellar_steward.mod',(dest/'descriptor.mod').read_text('utf8')+'\npath="mod/stellar_steward"')

def load_list(template,controller):
    mods=['mod/'+observer.MOD_KEY+'.mod']
    if controller=='advisor':
        mods.append('mod/stellar_steward.mod')
    if template in ('smoke','contingency'):
        mods.append('mod/'+crisis.MOD_KEY+'.mod')
    return json.dumps(dict(disabled_dlcs=[],enabled_mods=mods))+'\n'


def _mod_files(root):
    # Check directory entries before descending. Never follow a reparse point.
    st=root.lstat()
    if getattr(st,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT or stat.S_ISLNK(st.st_mode):
        raise ValueError('Linked mod content')
    if stat.S_ISDIR(st.st_mode):
        if root.name.endswith('.mod'):
            raise ValueError('Descriptor must be a file')
        for child in root.iterdir():
            yield from _mod_files(child)
    elif stat.S_ISREG(st.st_mode) and st.st_nlink==1:
        yield root
    else:
        raise ValueError('Non-regular or linked mod content')


def _hash_files(root,files):
    h=hashlib.sha256()
    for f in sorted(files):
        h.update(f.relative_to(root).as_posix().encode()+b'\0')
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()

def fingerprint(root:Path)->str:
    return _hash_files(root,_mod_files(root))

def _sprint_sources(game):
    # A private worker can have a read-only common directory junction. Pass
    # the verified data tree to the strict tool. Output stays under profile/mod.
    root=Path(game).resolve(strict=True)
    common=(root/'common').resolve(strict=True)
    if common.name!='common' or (root/'launcher-settings.json').read_bytes()!=(
        common.parent/'launcher-settings.json').read_bytes():
        raise ValueError('Mismatched game data root')
    return common.parent


def prepare(profile:Path,source:Path,tag:str,template:str,params:dict,*,steward=None,game=None,monthly=False):
    """Prepare one new profile, without ever writing through the source save."""
    if not isinstance(tag,str) or not _ID.fullmatch(tag):raise ValueError('Invalid run tag')
    start,stop=check_input(inspect_save(source),template,params)
    if monthly and (template!='campaign' or start!=0):
        raise ValueError('Monthly capture requires a day-zero campaign')
    profile=Path(profile)
    profile.mkdir(parents=True,exist_ok=False)
    target=profile/'save games/lab/seed.sav'
    target.parent.mkdir(parents=True)
    shutil.copyfile(source,target)
    info=inspect_save(target)
    check_input(info,template,params)
    _write(profile/'continue_game.json',json.dumps(dict(title='save games/lab/seed',desc='Lab',date=date(start))))
    _write(profile/'settings.txt','''language="l_english"
graphics={
 size={ x=1280 y=720 }
 fullScreen=no
 borderless=no
 renderer=1
 shadowSize=1024
 multi_sampling=0
 vsync=no
}
sound_fx_volume=0.000000
music_volume=0.000000
master_volume=0.000000
autosave='''+('2' if monthly else '1' if template in ('orders','decade','campaign') else '0')+'''
autosave_to_cloud=no
tutorial=0
show_startup_game_info="Corona Borealis v4.6"
''')
    _write(profile/'pdx_settings.txt','''"Graphics"={
 "display_mode"={ value="windowed" version=0 }
 "windowed_resolution"={ value="1280x720" version=0 }
}
"System"={ "language"={ value="l_english" version=0 } }
''')
    mods=profile/'mod'
    folder=observer.build_observer(mods,run_id=tag)
    # Only the unique human at load may emit the series. No global AI sweeps.
    file=folder/'events/sstobs_events.txt'
    from .panel17 import protect
    redundancy=template=='campaign' and params['months']==240
    observer_body=file.read_text('utf8').replace('is_ai = no','has_country_flag = sstlab_observed')
    file.write_text(protect(observer_body) if redundancy else observer_body,encoding='utf8',newline='\n')
    files=(fleet.measurement_files()|parity.parity_files()|progress.progress_files(tag)|
           attrition.attrition_files(tag)|civil.civil_files(tag))
    extra={}
    if template in ('orders','sensors'):
        from .orders16 import order_files
        capture=order_files(tag)
        if template=='sensors':
            from .sensors17 import sensor_files
            path='events/sstlab_orders.txt'
            key='immediate = {'
            if key not in capture[path]:
                raise ValueError('Missing order entry point')
            capture[path]=capture[path].replace(key,key+' country_event = { id = sstsense.1 }',1)
            capture.update(sensor_files(tag,start,stop))
            extra['sensors']=1
        if files.keys() & capture.keys():
            raise ValueError('Overlapping order trace files')
        files.update(capture)
        extra['orders']=1
    if game is not None and (template in ('contingency','smoke') or
                             (params['controller']=='advisor' and (Path(game)/'common/technology').is_dir())):
        from .casualty import casualty_files
        from .technology import technology_files
        science,table=technology_files(tag,_sprint_sources(game))
        casualties=casualty_files(tag)
        if set(files)&(science.keys()|casualties.keys()) or set(science)&set(casualties):
            raise ValueError('Overlapping lab components')
        files.update(science)
        files.update(casualties)
        extra=dict(technology=table,casualties=1)
    panel_entry=''
    if template in ('panel','decade','campaign'):
        from .panel17 import compile_panel
        from . import drift17
        from .runner import digest
        extra['panel_rule']=digest(drift17.__file__)
        if template in ('decade','campaign'):
            from . import forecast18
            extra['trend_rule']=digest(forecast18.__file__)
        probes,panel_entry,extra['panel']=compile_panel(tag,target)
        if template=='campaign' and params['months']==240:
            from .panel17 import mirror
            name='events/sstlab_panel.txt'
            probes[name]=mirror(probes[name])
            extra['panel_mirror']=1
        files.update(probes)
        if template=='campaign':
            from .actions19 import hooks
            files.update(hooks(tag,extra['panel']))
            extra['move_trace_version']=2
            if monthly:
                from . import fleets24
                files.update(fleets24.hooks())
                extra['monthly_capture']=1
    if redundancy:
        extra['checkpoint_mirror']=1
        files={k:protect(v) for k,v in files.items()}
    for fn,body in files.items():
        _write(folder/fn,body)
    events=_events(tag,template,params['controller'],census='technology' in extra)
    if params['controller'] in _TRIALS:
        from .economy18 import compile_trial
        if start!=0:
            raise ValueError('Day-zero experiments only')
        action,extra['decisions']=compile_trial(tag,target,extra['panel'],params['controller'])
        if template=='campaign':
            from .actions19 import campaign_files
            if not game:raise ValueError('Campaign requires a local game')
            managed,initializer=campaign_files(_sprint_sources(game),extra['decisions'],params['months'])
            if params['months']==240:
                from .invest25 import mirror
                name='events/sst_manage19.txt'
                managed[name]=mirror(managed[name])
                extra['action_mirror']=1
            for fn,body in managed.items():
                _write(folder/fn,body)
            action+='\n'+initializer
            extra['management']=1
        marker='log = "SSTLAB|1|'+tag+'|OPEN|[GetDate]"'
        if events.count(marker)!=1:
            raise ValueError('Missing opening checkpoint')
        events=events.replace(marker,marker+'\n'+action)
    if panel_entry:
        events=events.replace('country_event = { id = sstobs.1 }',panel_entry+'\ncountry_event = { id = sstobs.1 }',1)
    _write(folder/'events/sstlab_events.txt',protect(events) if redundancy else events)
    _write(folder/'common/on_actions/sstlab_load.txt',
           'on_single_player_save_game_load = { events = { sstlab.1 } }')
    policy={}
    if params['controller'] in ('reference','sprint_reference',*_ACTIVE):
        from work.ai_native14 import build_policy
        from work.ai_tech14 import build_tech_policy
        if not game:raise ValueError('Need a dedicated local installation')
        policy={'budget':build_policy(game,folder),'tech':build_tech_policy(game,folder)}
        if params['controller'] in _SPRINT:
            from work.ai_sprint14 import build_sprint_policy
            policy['sprint']=build_sprint_policy(_sprint_sources(game),folder)
    if params['controller']=='advisor':
        _copy_steward(steward,mods)
        pages,spec=advisor.build_advisor(mods/'stellar_steward',tag)
        if spec['missing'] or max(spec['depth'].values())>=5:
            raise ValueError('Incomplete or unsafe advisor program')
        for fn,body in pages.items():
            _write(folder/fn,body)
    if template in ('smoke','contingency'):
        crisis.build_crisis(mods,run_id=tag,smoke=template=='smoke')
    _write(profile/'dlc_load.json',load_list(template,params['controller']))
    commands,checkpoints=_schedule(start,stop,template,params['controller'],monthly=monthly)
    _write(profile/'commands_at_date.txt',commands)
    config={'template':template,'params':params,'run_id':tag,'start':start,'stop':stop,
            'profile_hash':fingerprint(mods),'checkpoint_dates':list(map(date,checkpoints)),
            'baseline_info':info,'program_version':1,'policy':policy,'civil':1}
    if params['controller']=='advisor':config['advisor']=spec
    config.update(extra)
    _write(profile/'plan.json',json.dumps(config,indent=2))
    return config

def arguments(plan:dict):
    """Process arguments, one OS argument each. Never interpreted by a shell."""
    days=plan['stop']-plan['start']+1
    if not 2<=days<=72001:raise ValueError('Invalid interval')
    flags=['-gdpr-compliant','--continuelastsave',f'-igc=fast_forward {days}',
           '-gamestatetimer','-debug_mode']
    if plan.get('monthly_capture')==1:
        flags[2]='-igc=game_paused false'
    if plan['params']['random']=='saved':flags.append('-loadrandomseed')
    return flags
