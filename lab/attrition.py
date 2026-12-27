"""Read-only on_action telemetry for a single marked Stellaris lab country.

OA references are lines in 4.6.2 common/on_actions/00_on_actions.txt.
Records are observations, not additive casualty counts. A conquest also fires
the transfer callback. Occupation is a controller change, not an ownership
change. No names, positions, country IDs or planet IDs are logged.
"""
from __future__ import annotations

from collections import defaultdict
import re


class AttritionError(ValueError):
    """Malformed or inconsistent attrition observations."""


_GATE='is_multiplayer = no is_ironman = no'
_TRACKED='has_country_flag = sstlab_observed'
_OWNER='exists = owner owner = { '+_TRACKED+' }'
_FROM='exists = from from = { '+_TRACKED+' }'
_OLD='exists = fromfrom fromfrom = { '+_TRACKED+' }'
_PARTY='OR = { '+_TRACKED+' AND = { '+_FROM+' } }'
_OUT=_OLD+' exists = from from = { NOT = { '+_TRACKED+' } }'
_IN=_FROM+' exists = fromfrom fromfrom = { NOT = { '+_TRACKED+' } }'

# Keep event identifiers stable for log provenance. Never use is_ai to identify
# the original participant: the simulation controller can change during a run.
_ROWS=(
    # OA 3736: This is the destroyed country. From is an optional destroyer.
    ('country_destroyed','country',_TRACKED,'END_LOSS'),
    # OA 3492-3565: carrier root; From is the new owner, FromFrom the old one.
    ('colony_transfer','carrier',_OUT,'TRANSFER_OUT'),
    ('colony_transfer','carrier',_IN,'TRANSFER_IN'),
    ('colony_transfer','carrier',_FROM+' NOT = { exists = fromfrom }','NEW_OWNERSHIP'),
    ('colony_conquer','carrier',_OUT,'CONQUERED_FROM_US'),
    ('colony_conquer','carrier',_IN,'CONQUERED_BY_US'),
    # OA 3472: From is invalid on loss of ownership. Only FromFrom is usable.
    ('colony_ownerless','carrier',_OLD,'OWNERLESS'),
    # OA 1378: fires before owner/controller are cleared. The separate OA 1400
    # bombardment-destruction hook fires afterwards and cannot establish victim.
    ('colony_destroyed','carrier',_OWNER,'COLONY_DESTROYED'),
    ('colonized','carrier',_OWNER,'COLONIZED'),
    ('capital_changed','carrier',_OWNER,'CAPITAL_SET'),
    # OA 2936-2961: From is the owner, FromFrom the (previous) occupier.
    ('planet_occupied','carrier',_FROM,'OCCUPIED'),
    ('planet_returned','carrier',_FROM,'RETURNED'),
    # OA 889-912, 2261-2286: independent combat evidence.
    ('colony_defenders_win','country',_TRACKED,'DEFENSE_WON'),
    ('colony_defenders_lose','country',_TRACKED,'DEFENSE_LOST'),
    ('colony_zero_pops','carrier',_OWNER,'ZERO_POPS_BOMBARDMENT'),
    ('colony_zero_pops_ground_combat','carrier',_OWNER,'ZERO_POPS_GROUND'),
    # OA 3451-3466: the rebel country is ROOT. Only the pre-switch callback
    # can still correlate From.owner to the original owner.
    ('rebels_take_planet','country','exists = from from = { '+_OWNER+' }','REBELS_TAKE_COLONY'),
    # OA 2702 is emitted for all participants at war start. OA 2080/2091
    # also record joining or leaving, without assuming the entire war ended.
    ('war_beginning','country',_TRACKED,'WAR_BEGIN'),
    ('war_entered','country',_TRACKED,'WAR_ENTERED'),
    ('war_exited','country',_TRACKED,'WAR_EXITED'),
    ('war_ended','country',_PARTY,'WAR_END'),  # OA 2730: loser or main winner
    ('war_won','country',_TRACKED,'WAR_LEADER_WON'),
    ('war_lost','country',_TRACKED,'WAR_LEADER_LOST'),
    ('status_quo','country',_PARTY,'STATUS_QUO'),
    ('status_quo_forced','country',_PARTY,'STATUS_QUO_FORCED'),
    ('country_released_in_war','country',_OLD,'TERRITORY_RELEASED_IN_WAR'),
    # OA 4638-4682: the subject is ROOT on entry but FROM on integration.
    ('becoming_subject','country',_TRACKED,'BECAME_SUBJECT'),
    ('subject_integrated','country',_FROM,'INTEGRATED_BY_OVERLORD'),
    ('released_as_vassal','country',_FROM,'SECTOR_RELEASED_AS_VASSAL'),
)

# These monthly checks are *states*, not proof of a new uprising that day.
# Both 02_strategic_situations.txt:151 and 16_forceofwill_situations.txt:338
# set the recent flag. It can remain set for years and identifies no colony.
_STATES={
    'STATE_PLANETARY_REVOLT':'any_situation = { is_situation_type = situation_planetary_revolt }',
    'STATE_IDEOLOGICAL_REVOLT':'any_situation = { is_situation_type = situation_ideological_revolt }',
    'STATE_RECENT_REBELLION':'has_country_flag = had_recent_successful_rebellion',
}
KINDS=frozenset(row[-1] for row in _ROWS)|frozenset(_STATES)
_HEADER=re.compile(
    r'(?:\[[^\[\]\r\n]{1,100}\]\s*:?\s*){0,4}?'
    r'(?:\[([0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2})\] Log effect, file: [A-Za-z0-9_./\\ -]{1,180} line: [0-9]{1,9}\.)?')


def _marker(tag):
    if not isinstance(tag,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}',tag):
        raise AttritionError('Invalid run tag')
    return 'SST_ATTRITION|'+tag+'|'


def attrition_files(tag: str) -> dict[str,str]:
    """Return two mod-relative files. The only effect is writing log lines."""
    marker=_marker(tag)
    events=['namespace = sstatloss']
    hooks=defaultdict(list)
    def log(kind):
        return 'log = "'+marker+kind+'|[GetDate]"'
    def add(hook,scope,check,body):
        token='sstatloss.'+str(len(events))
        hooks[hook].append(token)
        events.append(scope+'_event = {\n    id = '+token+
                      '\n    is_triggered_only = yes\n    hide_window = yes\n    trigger = { '+
                      _GATE+' '+check+' }\n    immediate = {\n        '+body+'\n    }\n}')
    for hook,scope,check,kind in _ROWS:
        add(hook,scope,check,log(kind))
    pulse='\n        '.join('if = { limit = { '+test+' } '+log(kind)+' }'
                          for kind,test in _STATES.items())
    add('monthly_pulse_country','country',_TRACKED,pulse)
    actions=['on_'+key+' = { events = { '+' '.join(ids)+' } }' for key,ids in hooks.items()]
    return {'events/sstlab_attrition.txt':'\n\n'.join(events)+'\n',
            'common/on_actions/sstlab_attrition.txt':'\n'.join(actions)+'\n'}


def _date(raw):
    if not re.fullmatch(r'[0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2}',raw):
        raise AttritionError('Invalid game date')
    y,m,d=map(int,raw.split('.'))
    if not y or not 1<=m<=12 or not 1<=d<=30:
        raise AttritionError('Out-of-range game date')
    return f'{y:04d}.{m:02d}.{d:02d}'


def parse_attrition(text: str, tag: str) -> list[dict]:
    """Decode SST_ATTRITION|<tag>|<kind>|<date> records for a single run.

    Preserve repeated same-day observations as separate events. Only a single
    END_LOSS is terminal. Same-tick cleanup may still fire after destruction.
    An empty list or missing END_LOSS cannot by itself establish survival.
    """
    marker=_marker(tag)
    if not isinstance(text,str):raise AttritionError('Decoded log text required')
    output=[]
    end=None
    for n,line in enumerate(text.lstrip('\ufeff').splitlines(),1):
        if marker not in line:continue
        head,_,payload=line.partition(marker)
        match=_HEADER.fullmatch(head.strip()) if len(head)<=700 else None
        if not match or line.count('SST_ATTRITION|')!=1 or len(payload)>100:
            raise AttritionError(f'Invalid attrition record at line {n}')
        fields=payload.strip().split('|')
        if len(fields)!=2 or fields[0] not in KINDS:
            raise AttritionError(f'Unexpected attrition event at line {n}')
        kind,date=fields[0],_date(fields[1])
        if match[1] and _date(match[1])!=date:
            raise AttritionError(f'Log date mismatch at line {n}')
        if output and date<output[-1]['date']:
            raise AttritionError(f'Out-of-order attrition event at line {n}')
        if end and (date!=end or kind=='END_LOSS'):
            raise AttritionError(f'Conflicting terminal loss at line {n}')
        if kind=='END_LOSS':end=date
        output.append(dict(date=date,kind=kind))
    return output
