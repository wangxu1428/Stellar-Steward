"""Read-only Stellaris 4.6.2 lab progress records.

Embed progress_effect(tag) at the same checkpoints as fleet and parity.
progress_files(tag) also emits narrowly scoped action hooks. Without a tag,
progress_files() emits just the numeric and scripted-localization definitions.

Eligibility is technology potential (including prerequisite potential), NOT
an offer. The engine docs expose no per-project completion fraction here.
Counts are country totals; component lists cover the explicitly watched keys.
"""
from __future__ import annotations

from collections import Counter
import re


class ProgressError(ValueError):
    """Malformed, misplaced or truncated progress records."""


def _ids(prefix, names):
    return tuple(prefix+name for name in names.split())


TECHS = _ids('tech_', '''
    administrative_ai self_aware_logic basic_science_lab_2 basic_science_lab_3
    alloys_1 alloys_2 advanced_metallurgy_1 advanced_metallurgy_2
    assembly_pattern construction_templates destroyers cruisers battleships titans
    battleship_build_speed starbase_3 starbase_4 starbase_5 mega_engineering mega_shipyard
    shields_5 ship_armor_5 zero_point_power hyper_drive_3 combat_computers_2
    combat_computers_3 combat_computers_autonomous arc_emitter_1 arc_emitter_2
    energy_lance_2 kinetic_artillery_2 energy_torpedoes_2 strike_craft_3 disruptors_3
    doctrine_navy_size_1 doctrine_navy_size_4 doctrine_fleet_size_1 doctrine_fleet_size_5
    maulers weavers harbingers stingers growth_chamber_2
    repeatable_improved_shield_output repeatable_improved_armor_output
    repeatable_weapon_type_energy_damage repeatable_weapon_type_energy_fire_rate
''')
_TREES = '''
    adaptability aptitude archivism diplomacy discovery domestication domination enmity
    expansion harmony logistics mercantile politics prosperity statecraft subterfuge
    supremacy synchronicity unyielding versatility cloning cybernetics cybernetics_assimilator
    genetics modularity mutation nanotech psionics psionics_shroud purity synthetics virtuality
'''.split()
TRADITIONS = tuple(f'tr_{tree}_{end}' for tree in _TREES for end in ('adopt','finish')) + _ids('tr_', '''
    supremacy_fleet_logistical_corps supremacy_master_shipwrights supremacy_war_games
    supremacy_overwhelming_force supremacy_great_game discovery_to_boldly_go
    discovery_databank_uplinks discovery_science_division discovery_polytechnic_education
    discovery_faith_in_science prosperity_sct prosperity_administrative_operations
    prosperity_public_works prosperity_interstellar_franchising prosperity_pursuit_of_profit
    harmony_kinship synchronicity_kinship_gestalt domination_workplace_motivators
    virtuality_1 virtuality_2 virtuality_3 virtuality_4 virtuality_5
''')
PERKS = _ids('ap_', '''
    engineered_evolution the_flesh_is_weak organo_machine_interfacing
    organo_machine_interfacing_assimilator synthetic_evolution mind_over_matter synthetic_age
    defender_of_the_galaxy_nomads defender_of_the_galaxy force_of_will become_the_crisis
    cosmogenesis behemoths galactic_hyperthermia wanderlust archaeoengineers lord_of_war
    hydrocentric enigmatic_engineering nihilistic_acquisition colossus world_shaper
    galactic_force_projection interstellar_dominion grasp_the_void eternal_vigilance
    eternal_vigilance_nomads galactic_contender technological_ascendancy one_vision
    consecrated_worlds mastery_of_nature imperial_prerogative executive_vigor
    transcendent_learning shared_destiny voidborn master_builders galactic_wonders
    galactic_wonders_utopia galactic_wonders_megacorp galactic_wonders_utopia_and_megacorp
    machine_worlds hive_worlds arcology_project xeno_compatibility universal_transactions
    detox mechromancy weather_control
''')
# Only flags explicitly present in policy_flags are read. For example, the
# three economic-policy options expose only economic_policy_military. A false
# flag cannot tell civilian from balanced policy or an inapplicable policy.
POLICIES = tuple('''
    economic_policy_military research_restriction_dangerous_encouraged
    research_restriction_no_restriction research_restriction_dangerous_forbidden
    trade_conversion_default trade_conversion_consumer_goods trade_conversion_unity
    trade_conversion_trade_league trade_conversion_holy_covenant trade_conversion_mutual_aid
    trade_conversion_knowledge_exchange resettlement_allowed resettlement_not_allowed
    ai_outlawed ai_servitude ai_full_rights robots_allowed robots_outlawed
    unrestricted_wars liberation_wars no_wars diplo_stance_supremacist
    orbital_bombardment_selective orbital_bombardment_indiscriminate
    orbital_bombardment_armageddon orbital_bombardment_devastation
'''.split())
EDICTS = tuple('''
    fleet_supremacy research_subsidies research_subsidies_wilderness
    fuel_gases shield_gases motes_kinetic motes_explosives motes_armor
    crystalline_sensors crystal_focus grand_fleet nanotech_alloy_augmentation
'''.split())
_AREAS = ('physics','society','engineering')
_MEGA = ('0','1','2','3','restored')
_BUILDINGS = _ids('building_', '''
    research_lab_1 research_lab_2 research_lab_3 foundry_1 foundry_2 foundry_3
    stronghold fortress
''')
_DISTRICTS = _ids('district_', 'city nexus hive mining generator farming')
_SHIP_SIZES = tuple('''
    corvette frigate destroyer cruiser battleship titan juggernaut colossus
    mauler_stage_1 weaver_stage_1 harbinger_stage_1 stinger_stage_1
'''.split())
_POLICY_TYPES = tuple('''
    war_doctrine war_philosophy economic_policy trade_policy orbital_bombardment
    physics_research_policy society_research_policy engineering_research_policy
    research_restriction_policy resettlement drone_policy artificial_intelligence_policy
    robot_pop_policy fleet_doctrine weapon_preference defense_preference
'''.split())
_GATE = ('is_multiplayer = no is_ironman = no is_country_type = default '
         'has_country_flag = sstlab_observed')
_FLAGS = {
    'policy_active':'has_country_flag = sstlab_policy',
    'researching_any':'is_researching_any_technology = yes',
    'ai':'is_ai = yes', 'at_war':'is_at_war = yes',
    'gestalt':'is_gestalt = yes', 'machine_empire':'is_machine_empire = yes',
    'individual_machine':'is_individual_machine = yes',
    'bio_ships':'country_uses_bio_ships = yes', 'standard_sizes':'uses_standard_ship_sizes = yes',
}
_FLAGS.update({f'{a}_tier_{i}':f'can_research_tier = {{ area = {a} tier = {i} }}'
               for a in _AREAS for i in range(1,6)})
_FILTERS = {
    'researched':('has_technology',TECHS),
    'researching':('is_researching_technology',TECHS),
    'offered':('has_tech_option',TECHS),
    'eligible':('can_research_technology',TECHS),
    'traditions':('has_tradition',TRADITIONS),
    'perks':('has_ascension_perk',PERKS),
    'policies':('has_policy_flag',POLICIES),
    'edicts':('has_edict',EDICTS),
}


def _complex(trigger, parameters):
    return ('complex_trigger_modifier = { trigger = '+trigger+
            ' parameters = { '+parameters+' } mode = add }')


def _measurements():
    # 4.6.2 triggers.log 1032-1047, 2016-2026, 2076-2115, 3667,
    # 3814, 4670 and 4791. Scope is the one marked country throughout.
    out = {k:'add = trigger:'+k for k in (
        'days_passed','num_researched_techs','num_rare_techs','num_repeatable_techs',
        'num_tradition_categories','num_ascension_perks','num_ascension_perk_slots',
        'num_planetary_ascension_tiers','num_owned_colonies','num_starbases')}
    for a in _AREAS:
        out['options_'+a] = _complex('count_tech_options','area = '+a)
    for k in ('shipyard','orbital_ring_shipyard','anchorage'):
        out[k] = _complex('count_starbase_modules',f'type = {k} include_being_constructed = no')
        if k!='anchorage':
            out[k+'_including_construction'] = _complex(
                'count_starbase_modules',f'type = {k} include_being_constructed = yes')
    for stage in _MEGA:
        name='mega_shipyard_'+stage
        out[name] = _complex('count_owned_megastructure','limit = { is_megastructure_type = '+name+' }')
    out['num_buildings'] = _complex('num_buildings','type = any in_construction = no')
    # 4.6.2 rejects type=any plus in_construction=yes even in country scope.
    # Keep old field offsets. Version 2 records an explicit unavailable value.
    out['buildings_in_construction'] = ''
    out['colonies_building'] = _complex('count_owned_colony','limit = { has_building_construction = yes }')
    out['num_districts'] = _complex('num_districts','type = any')
    out['num_zones'] = _complex('num_zones','type = any')
    for k in _BUILDINGS:
        out[k] = _complex('num_buildings',f'type = {k} disabled = no in_construction = no')
    for k in _DISTRICTS:
        out[k] = _complex('num_districts','type = '+k)
    return out


_VALUES = _measurements()
# Pack up to 10 vanilla yes/no predicates into an exact integer. The sentinel
# bit prevents a broken or missing script value returning 0 from looking valid.
_GROUPS = {'flags':_FLAGS}
_GROUPS.update({group:{k:trigger+' = '+k for k in keys}
                for group,(trigger,keys) in _FILTERS.items()})
_MASKS = {(name,start):tuple(checks)[start:start+10]
          for name,checks in _GROUPS.items() for start in range(0,len(checks),10)}
_CHUNKS = {start:tuple(_VALUES)[start:start+6] for start in range(0,len(_VALUES),6)}
_FIELDS = (*_VALUES,*_MASKS)
_TAG = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}')


def _marker(tag):
    if not isinstance(tag,str) or not _TAG.fullmatch(tag):
        raise ProgressError('Invalid progress run tag')
    return 'SST_PROGRESS|'+tag+'|'


def _loc(key):
    i,j = divmod(_FIELDS.index(key),26)
    return 'GetSstpg'+chr(97+i)+chr(97+j)


def _numeric_files():
    script,loc=[],[]
    for i,key in enumerate(_FIELDS):
        name=f'sstpg_probe_{i}'
        if isinstance(key,str):
            body='base = 0 '+_VALUES[key]
        else:
            checks=_GROUPS[key[0]]
            bits=_MASKS[key]
            lines=[f'base = {1<<len(bits)}']
            lines.extend('modifier = { '+checks[k]+' add = '+str(1<<j)+' }'
                         for j,k in enumerate(bits))
            body='\n    '.join(lines)
        script.append(name+' = { '+body+' }')
        loc.append('defined_text = { name = '+_loc(key)+' value = value:'+name+' }')
    return {'common/script_values/sstlab_progress.txt':'\n'.join(script)+'\n',
            'common/scripted_loc/sstlab_progress.txt':'\n'.join(loc)+'\n'}


# Each action is a direct native observation. Never convert completion events
# to guessed expenditures, and never assume every grant came from research.
_ACTIONS = {
    'tech_increased':('country','last_increased_tech',TECHS),
    'ship_built':('ship','is_ship_size',_SHIP_SIZES),
    'building_complete':('carrier','last_building_changed',_BUILDINGS),
    'district_complete':('carrier','last_district_changed',_DISTRICTS),
    'colonized':('carrier',None,()),
    'policy_changed':('country','last_changed_policy',_POLICY_TYPES),
    'tradition_picked':('country',None,()),
    'ascension_perk_picked':('country',None,()),
}


def _action_files(tag):
    prefix=_marker(tag)+'ACTION|[GetDate]|'
    events=['namespace = sstpg']
    hooks=[]
    for n,(action,(scope,trigger,keys)) in enumerate(_ACTIONS.items(),1):
        token='sstpg.'+str(n)
        hooks.append(f'on_{action} = {{ events = {{ {token} }} }}')
        gate=_GATE if scope=='country' else 'exists = owner owner = { '+_GATE+' }'
        def log(key):
            return 'log = "'+prefix+action+'|'+key+'"'
        lines=[]
        for key in keys:
            branch='else_if' if lines else 'if'
            lines.append(branch+' = { limit = { '+trigger+' = '+key+' } '+log(key)+' }')
        lines.append('else = { '+log('other')+' }' if lines else log('any'))
        events.append(scope+'_event = {\n    id = '+token+
                      '\n    is_triggered_only = yes\n    hide_window = yes\n    trigger = { '+gate+
                      ' }\n    immediate = {\n        '+'\n        '.join(lines)+'\n    }\n}')
    return {'events/sstlab_progress.txt':'\n\n'.join(events)+'\n',
            'common/on_actions/sstlab_progress.txt':'\n'.join(hooks)+'\n'}


def progress_files(tag: str|None=None) -> dict[str,str]:
    """Mod-relative definitions. Pass the same tag as the effect to include action hooks."""
    files=_numeric_files()
    if tag is not None:files.update(_action_files(tag))
    return files


def progress_effect(tag: str='checkpoint') -> str:
    """Annual checkpoint, scoped to the marked single-player lab country only."""
    prefix=_marker(tag)
    def log(payload):
        return 'log = "'+prefix+payload+'"'
    def value(key):
        return '[This.'+_loc(key)+']'
    lines=[log('BEGIN|[GetDate]|2')]
    for start,keys in _CHUNKS.items():
        lines.append(log('VALUE|'+str(start)+'|'+'|'.join(
            'NA' if k=='buildings_in_construction' else value(k) for k in keys)))
    for group,start in _MASKS:
        lines.append(log(f'MASK|{group}|{start}|'+value((group,start))))
    lines.append(log('END|[GetDate]'))
    return 'if = { limit = { '+_GATE+' }\n    '+'\n    '.join(lines)+'\n}\n'


_HEADER = re.compile(
    r'(?:\[[^\[\]\r\n]{1,100}\]\s*:?\s*){0,4}?'
    r'(?:\[([0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2})\] Log effect, file: [A-Za-z0-9_./\\ -]{1,180} line: [0-9]{1,9}\.)?')


def _date(text):
    if not re.fullmatch(r'[0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2}',text):
        raise ProgressError('Invalid game date')
    y,m,d=map(int,text.split('.'))
    if not y or not 1<=m<=12 or not 1<=d<=30:
        raise ProgressError('Invalid game date')
    return f'{y:04d}.{m:02d}.{d:02d}'


def _counter(token):
    if not re.fullmatch(r'[0-9]{1,12}(?:\.0{1,10})?',token):
        raise ProgressError('Invalid or missing progress number')
    return int(token.split('.')[0])


def _report(tag,date,counts,masks,events):
    if set(counts)!=set(_VALUES) or set(masks)!=set(_MASKS):
        raise ProgressError('Missing progress channels')
    groups={name:[] for name in _GROUPS}
    for code,keys in _MASKS.items():
        bits=masks[code]
        if bits >> len(keys)!=1:
            raise ProgressError('Bad progress mask sentinel')
        groups[code[0]].extend(k for j,k in enumerate(keys) if bits & (1<<j))
    flags=groups.pop('flags')
    tiers={area:[i for i in range(1,6) if f'{area}_tier_{i}' in flags] for area in _AREAS}
    mega=sum(counts['mega_shipyard_'+level]*size for level,size in zip(_MEGA,(0,5,10,20,20)))
    # Base slots only. Occupation, extra capacity modifiers, mobile shipyards
    # and construction queues are not represented as free working slots.
    modules=counts['shipyard']+counts['orbital_ring_shipyard']
    return dict(tag=tag,date=date,values=counts,flags=flags,policy_active='policy_active' in flags,
                researching_any='researching_any' in flags,tiers=tiers,
                shipyard_modules=modules,mega_shipyard_base_slots=mega,
                base_shipyard_slots=modules+mega,tech_fraction=None,events=events,
                event_counts=dict(Counter(e['kind'] for e in events)),**groups)


def parse_progress_series(text: str, tag: str='checkpoint') -> list[dict]:
    """One record per checkpoint. Events are those since the previous checkpoint.

    Entries after the final full checkpoint cannot be credited retroactively.
    Missing run tags yield an empty list; a partial frame is a hard error.
    """
    prefix=_marker(tag)
    if not isinstance(text,str):raise ProgressError('Decoded log text required')
    series=[]
    pending=[]
    date=last=None
    for line in text.lstrip('\ufeff').splitlines():
        if prefix not in line:continue
        header,_,raw=line.partition(prefix)
        if len(header)>700 or len(raw)>256 or line.count('SST_PROGRESS|')!=1:
            raise ProgressError('Invalid progress framing')
        match=_HEADER.fullmatch(header.strip())
        if not match:raise ProgressError('Invalid progress header')
        kind,*fields=raw.strip().split('|')
        if kind in ('BEGIN','ACTION'):
            if date or not fields:raise ProgressError('Interrupted progress frame')
            stamp=_date(fields[0])
            if last and stamp<last:raise ProgressError('Time reversal')
            last=stamp
        else:
            if date is None:raise ProgressError('Missing progress frame')
            stamp=date
        if match[1] and _date(match[1])!=stamp:raise ProgressError('Mismatched log date')
        if kind=='ACTION':
            if len(fields)!=3 or fields[1] not in _ACTIONS:raise ProgressError('Invalid action type')
            keys=_ACTIONS[fields[1]][2]
            if fields[2] not in ((*keys,'other') if keys else ('any',)):
                raise ProgressError('Invalid action subject')
            pending.append(dict(date=stamp,kind=fields[1],subject=fields[2]))
        elif kind=='BEGIN':
            if len(fields)!=2 or fields[1] not in ('1','2') or series and series[-1]['date']>=stamp:
                raise ProgressError('Invalid or repeated progress frame')
            version=fields[1]
            date,counts,masks=stamp,{},{}
        elif kind=='VALUE':
            start=_counter(fields[0]) if fields else -1
            keys=_CHUNKS.get(start)
            if not keys or len(fields)!=len(keys)+1 or keys[0] in counts:
                raise ProgressError('Bad progress counters')
            for key,v in zip(keys,fields[1:]):
                if version=='2' and key=='buildings_in_construction':
                    if v!='NA':raise ProgressError('Unavailable native total')
                    counts[key]=None
                else:counts[key]=_counter(v)
        elif kind=='MASK':
            if len(fields)!=3:raise ProgressError('Invalid progress mask')
            code=(fields[0],_counter(fields[1]))
            if code in masks or code not in _MASKS:raise ProgressError('Unexpected progress mask')
            masks[code]=_counter(fields[2])
        elif kind=='END':
            if len(fields)!=1 or _date(fields[0])!=date:raise ProgressError('Invalid frame end')
            series.append(_report(tag,date,counts,masks,pending))
            date,pending=None,[]
        else:
            raise ProgressError('Unknown progress record')
    if date:raise ProgressError('Incomplete progress frame')
    return series
