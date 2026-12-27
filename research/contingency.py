"""Read public vanilla text definitions, never saves or executable code.

python -B research/contingency.py D:/steam/steamapps/common/Stellaris

The output contains facts and derived hull counts only. It deliberately does
not predict combat power from a crisis slider or assume a combat outcome.
"""
from collections import Counter
from pathlib import Path
import argparse
import csv
import json
import re


def _one(pattern, text):
    rows=re.findall(pattern,text,re.M)
    if len(rows)!=1:
        raise ValueError(f'Expected one {pattern!r}, found {len(rows)}')
    return rows[0]


def _blocks(text,key):
    for opening in re.finditer(r'(?m)^[ \t]*'+re.escape(key)+r'\s*=\s*\{',text):
        depth=1
        for token in re.finditer(r'"[^"]*"|[{}]',text[opening.end():]):
            depth+=int(token[0]=='{')-int(token[0]=='}')
            if not depth:
                yield text[opening.end():opening.end()+token.start()]
                break
        else:
            raise ValueError(f'Unclosed definition {key}')


def _block(text,key):
    found=list(_blocks(text,key))
    if len(found)!=1:raise ValueError(f'Expected one block {key}, found {len(found)}')
    return found[0]


def _num(text,key):
    return float(_one(r'^[ \t]*'+re.escape(key)+r'\s*=\s*(-?[0-9.]+)\s*$',text))


def _delay(text,event):
    values=set(re.findall(r'\{\s*id\s*=\s*crisis\.'+str(event)+r'\b(?:\s*days\s*=\s*(\d+))?(?:\s*random\s*=\s*(\d+))?',text))
    if len(values)!=1:raise ValueError(f'Ambiguous or missing schedule for {event}')
    d,j=next(iter(values))
    return [int(d or 0),int(j or 0)]


def _intervals(body,event):
    result={}
    for state,delay,jitter in re.findall(
        r'has_global_flag\s*=\s*ghost_signal_(\d)_flag\s*\}\s*carrier_event\s*=\s*\{\s*id\s*=\s*crisis\.'
        +str(event)+r'\s*days\s*=\s*(\d+)\s*random\s*=\s*(\d+)',body):
        if state in result:raise ValueError(f'Duplicate signal state {state}')
        result[state]=[int(delay),int(jitter)]
    if set(result)!=set('2345'):raise ValueError(f'Incomplete signal cycle {event}')
    return result


def _formation(source):
    counts={}
    for loop in _blocks(source,'while'):
        if 'create_ship' not in loop:continue
        name=_one(r'\bdesign\s*=\s*"(\w+)"',loop)
        if name in counts:raise ValueError(f'Duplicate ship loop {name}')
        counts[name]=int(_num(loop,'count'))
    if set(counts)!={'NAME_Euthanizer','NAME_Sterilizer'}:raise ValueError('Unrecognized contingency ships')
    return dict(big=counts['NAME_Euthanizer'],small=counts['NAME_Sterilizer'])


def project(mobile,guard,waves,extra,*,difficulty=6):
    """Scripted hull totals without intervening losses; difficulty 6 is GA."""
    if type(difficulty)!=int or difficulty not in range(7):raise ValueError('Unexpected difficulty')
    if type(waves)!=int or waves<=0 or any(type(n)!=int or n<=0 for n in [*mobile.values(),*guard.values()]):
        raise ValueError('Need positive integer fleet counts')
    if set(mobile)!=set(guard) or set(mobile)!={'big','small'}:raise ValueError('Mismatched ship classes')
    n=1+sum(difficulty>threshold for threshold in extra)
    def mult(group,k):
        return {kind:count*k for kind,count in group.items()}
    hub={k:guard[k]+waves*mobile[k] for k in mobile}
    return dict(per_hub=hub,four_hubs=mult(hub,4),reinforcement_fleets=n,
                per_dispatch=mult(mobile,n),four_dispatches=mult(mobile,4*n))


def inspect_game(root):
    """Extract known fields or fail visibly on changed definitions."""
    root=Path(root)
    def read(file):
        return re.sub(r'(?m)#.*$','',(root/file).read_text('utf-8-sig'))
    crisis=read('events/crisis_events_3.txt')
    events={}
    for part in re.split(r'(?m)^(?:country|carrier|ship|pop_group)_event\s*=\s*\{',crisis)[1:]:
        key=re.match(r'\s*id\s*=\s*crisis\.(\d+)\b',part)
        if key:
            if int(key[1]) in events:raise ValueError('Duplicate event id')
            events[int(key[1])]=part
    eff=read('common/scripted_effects/00_scripted_effects.txt')
    defense=_block(eff,'create_ai_planet_defense')
    mobile=_formation(_block(eff,'create_ai_fleet'))
    guard=_formation(defense)
    def times(body,key):
        return len(re.findall(r'\b'+re.escape(key)+r'\s*=\s*yes\b',body))
    waves=set()
    for i in range(2025,2029):
        if times(events[i],'create_ai_planet_defense')!=1 or _delay(events[i],2050)!=[0,0]:
            raise ValueError('Unexpected hub defense or cycle')
        waves.add(times(events[i],'create_ai_fleet'))
    if len(waves)!=1:raise ValueError('Hub wave counts differ')
    thresholds=[int(x) for x in re.findall(r'\bis_difficulty\s*>\s*(\d+)',events[2051])]
    if len(thresholds)+1!=times(events[2051],'create_ai_fleet'):
        raise ValueError('Unknown difficulty scaling')
    schedule=dict(
        natural_draw_to_warning=_delay(read('events/crisis_trigger_events.txt'),2005),
        warning_to_signal=_delay(events[2005],2022),warning_to_dispatch=_delay(events[2005],2024),
        hub_offsets=[_delay(events[2024],i) for i in range(2025,2029)],
        reinforcement=_intervals(events[2050],2051),army=_intervals(events[2052],2053),
        gate_above_ships=int(_one(r'\bnum_ships\s*>\s*(\d+)',events[2050])),
        gate_above_armies=int(_one(r'\bcount\s*>\s*(\d+)',events[2052])),
        retry=_delay(events[2050],2050),extra_fleets_above_difficulty=thresholds,
        arrival_rechecks_bombardment='has_orbital_bombardment' in events[2051],
        ordinary_devastation=int(_one(r'\bplanet_devastation\s*>=\s*(\d+)',events[2040])),
        final_devastation=int(_one(r'\bplanet_devastation\s*>=\s*(\d+)',events[2043])))
    static=read('common/static_modifiers/00_static_modifiers.txt')
    difficulty=_block(static,'difficulty_grand_admiral_npc')
    ai=_block(read('common/country_types/00_country_types.txt'),'ai_empire')
    bonuses={k:_num(difficulty,k) for k in ('ship_weapon_damage','ship_hull_mult','ship_armor_mult','ship_shield_mult')}
    tiers={str(i):{k:_num(_block(static,'ship_ghost_signal_'+str(i)),k)
                   for k in ('ship_fire_rate_mult','ship_tracking_add')} for i in range(1,6)}
    variables=read('common/scripted_variables/02_scripted_variables_component_cost.txt')
    hardening=_num(variables,'@hardening_T5')
    armor=read('common/component_templates/00_utilities.txt')
    shield=read('common/component_templates/00_utilities_shields.txt')
    sizes=read('common/ship_sizes/10_ai_ships.txt')
    designs={}
    names={'NAME_Euthanizer','NAME_Sterilizer','NAME_AI_Core','NAME_AI_Final_Core'}
    for block in _blocks(read('common/global_ship_designs/ai_ship_designs.txt'),'ship_design'):
        name=_one(r'^\s*name\s*=\s*"(\w+)"',block)
        if name not in names:continue
        comps=Counter(_one(r'\btemplate\s*=\s*"(\w+)"',slot) for slot in _blocks(block,'component'))
        size=_one(r'\bship_size\s*=\s*(\w+)',block)
        hull=_block(sizes,size)
        stats=dict(hull=_num(hull,'max_hitpoints'),size=size,components=dict(comps))
        for kind,defs in [('armor',armor),('shield',shield)]:
            base=0
            slots=0
            for slot in ('MEDIUM','LARGE'):
                key=slot+'_'+kind.upper()+'_5'
                if not comps[key]:continue
                part=next(t for t in _blocks(defs,'utility_component_template') if re.search(r'\bkey\s*=\s*"'+key+r'"',t))
                if not re.search(r'ship_'+kind+r'_hardening_add\s*=\s*@hardening_T5\b',part):
                    raise ValueError('Unknown hardening source '+key)
                ref=_one(r'\bship_'+kind+r'_add\s*=\s*(@\w+)',part)
                slots+=comps[key]
                base+=comps[key]*_num(variables,ref)
            if not slots:raise ValueError(f'Unexpected {kind} on {name}')
            stats[kind]=base+sum(map(float,re.findall(r'\bship_'+kind+r'_add\s*=\s*([\d.]+)',hull)))
            stats[kind+'_hardening']=round(hardening*slots,6)
        designs[name]=stats
    if names!=set(designs):raise ValueError('Missing core or mobile ship')
    final=Counter(re.findall(r'\bdesign\s*=\s*"(\w+)"',events[2035]))
    loadout=Counter()
    for name,count in final.items():
        for key,n in designs[name]['components'].items():loadout[key]+=n*count
    fields='range min_damage max_damage hull_damage shield_damage armor_damage shield_penetration armor_penetration'.split()
    guns={'ARC_EMITTER_2','TITAN_LASER','ENERGY_LANCE_1','ENERGY_TORPEDO_2','LARGE_PLASMA_3','MEDIUM_GAMMA_LASER'}
    rows=[l for l in read('common/component_templates/weapon_components.csv').splitlines() if l.strip()]
    stats={r['key']:{k:float(r[k]) for k in fields} for r in csv.DictReader(rows,delimiter=';') if r['key'] in guns}
    if set(stats)!=guns:raise ValueError('Missing weapon definitions')
    collateral=read('common/scripted_variables/03_scripted_variables_ships.txt')
    stats['TITAN_LASER'].update(collateral_range=_num(collateral,'@perdition_beam_collateral_range'),
                              collateral_damage=_num(collateral,'@perdition_beam_fleet_damage'))
    return dict(schedule=schedule,guard=guard,mobile=mobile,waves_per_hub=next(iter(waves)),
                ga=project(mobile,guard,next(iter(waves)),thresholds),ga_npc=bonuses,
                ai_empire_bonus_scale=_num(ai,'scaled_difficulty_bonuses'),ship_ghost_signal=tiers,
                final_cores=dict(final),final_components=dict(loadout),designs=designs,weapons=stats)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    print(json.dumps(inspect_game(parser.parse_args().root),indent=2,sort_keys=True,allow_nan=False))
