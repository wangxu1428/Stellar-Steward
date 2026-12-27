"""Anonymous monthly civil-risk evidence for private Stellaris 4.6.2 lab runs.

Only the on_monthly_pulse_country callback writes observations. Do not link
anonymous rows across months. A carrier includes an inhabited arkship. Native
population, amenities, and unemployment are raw engine units. Garrison strength
covers the controller's defensive and offensive armies on the carrier.
"""
from __future__ import annotations

import re

from .attrition import _HEADER, _date as _attrition_date


class CivilError(ValueError):
    """Malformed, inconsistent or interrupted civil observation."""


RESOURCES = ('consumer_goods', 'food', 'energy', 'minerals')
NOT_OBSERVED = ('timer_days_remaining', 'queued_unrest_event', 'cross_month_identity',
                'causal_attribution', 'future_situation_progress')
_TYPES = ('planetary', 'ideological')
_APPROACHES = {
    'planetary': ('approach_revolt_do_nothing', 'approach_revolt_distribute_amenities',
                  'approach_revolt_crackdown'),
    'ideological': tuple('approach_situation_ideological_revolt_' + s for s in
                         ('hands_off', 'distribute_amenities', 'crackdown',
                          'adopt_ideology', 'abandon_ideology')),
}
_REVOLT = {k: 'is_situation_type = situation_' + k + '_revolt' for k in _TYPES}
_ANY = 'OR = { ' + ' '.join(_REVOLT.values()) + ' }'
# 00_scripted_triggers.txt:4382. Actual deficit needs zero stock and negative
# income. has_deficit tracks a deficit situation that can persist after relief.
_MASKS = {
    'actual': {k: 'has_actual_deficit = { RESOURCE = '+k+' }' for k in RESOURCES},
    'deficit': {k: 'has_deficit = '+k for k in RESOURCES},
    'states': {k+'_revolt': 'any_situation = { '+v+' }' for k, v in _REVOLT.items()} | {
        'recent_rebellion': 'has_country_flag = had_recent_successful_rebellion',
        'unrest_event_open': 'has_active_event = { unrest.55 }',
    },
    'flags': {
        'owner_change': 'has_carrier_flag = 3_year_owner_change_flag',
        'recent_attempt': 'has_carrier_flag = recent_revolt_attempt',
        'unrest_timer': 'has_carrier_flag = unrest_timer',
        'culture_shock': 'has_culture_shock = yes',
        'ground_combat': 'has_ground_combat = yes',
        'bombardment': 'has_orbital_bombardment = yes',
        'join_revolt': 'has_modifier = instability_join_revolt',
        'is_ship': 'carrier_is_type = ship',
        'controller_is_owner': 'exists = controller controller = { is_same_value = prev.owner }',
    },
}
for _kind, _options in _APPROACHES.items():
    _MASKS[_kind] = {k: 'current_situation_approach = '+k for k in _options}

_PLANET = {'stability':'planet_stability', 'pop_amount':'pop_amount',
           'free_amenities':'free_amenities', 'num_unemployed':'num_unemployed',
           'garrison_strength':'planet_garrison_strength'}
_READINGS = _PLANET | {'progress':'situation_progress', 'speed':'situation_monthly_progress'}
# Broad screen uses vanilla's high-stability threshold (40). It is not the
# lower activation threshold (25). Active targets are sampled once, separately.
_RISK = ('pop_amount > 0 OR = { planet_stability < @stabilitylevel3 '
         'has_carrier_flag = unrest_timer has_modifier = instability_join_revolt } '
         'NOT = { any_targeting_situation = { '+_ANY+' } }')
# events/unrest_events.txt:6-62. This is a snapshot of unrest.50 preconditions,
# not a prediction that unrest.54 will fire, nor a reconstruction of its queue.
# The owner is the event's country root, not the carrier root of unrest.50.
_POTENTIAL = """
    planet_stability < @stabilitylevel2
    pop_amount >= 1000
    has_ground_combat = no
    has_orbital_bombardment = no
    exists = solar_system
    exists = owner
    exists = controller
    controller = { is_same_value = root }
    is_doomsday_planet = no
    NOR = {
        is_planet_class = pc_cosmogenesis_world
        has_carrier_flag = 3_year_owner_change_flag
        has_carrier_flag = recent_revolt_attempt
    }
    owner = {
        is_country_type = default
        NOR = {
            any_situation = { """ + _ANY + """ }
            has_country_flag = had_recent_successful_rebellion
            has_active_event = { unrest.55 }
        }
    }
    OR = {
        owner = { is_gestalt = yes }
        any_owned_species = { species_has_happiness_with_owner = prev.owner }
    }
"""
_COUNTS = {'risks': ('count_owned_colony', _RISK), 'situations': ('count_situation', _ANY)}
_KEYS = (*_MASKS, *_READINGS, *_COUNTS, 'estimate')


def _marker(tag):
    if not isinstance(tag, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}', tag):
        raise CivilError('Invalid civil observation tag')
    return 'SST_CIVIL|' + tag + '|'


def _loc(key):
    return 'GetSstcv' + chr(97 + _KEYS.index(key))


def _numeric():
    values, locs = [], []
    for key in _KEYS:
        if key in _MASKS:
            # Highest bit is a sentinel. Unresolved values returning zero fail.
            checks = _MASKS[key]
            body = 'base = ' + str(1 << len(checks))
            for i, test in enumerate(checks.values()):
                body += ' modifier = { ' + test + ' add = ' + str(1 << i) + ' }'
        elif key in _COUNTS:
            trigger, where = _COUNTS[key]
            # Offset by one for the same reason as the sentinel bit.
            body = ('base = 1 complex_trigger_modifier = { trigger = ' + trigger +
                    ' parameters = { limit = { ' + where + ' } } mode = add }')
        elif key == 'estimate':
            # 00_script_values.txt:149 already anticipates the first stage's
            # stability reduction. Never evaluate this for an active revolt.
            body = 'base = 0 add = value:potential_revolt_situation_monthly_progress_estimation'
        else:
            body = 'base = 0 add = trigger:' + _READINGS[key]
        name = 'sstcv_probe_' + key
        values.append(name + ' = { ' + body + ' }')
        locs.append('defined_text = { name = ' + _loc(key) + ' value = value:' + name + ' }')
    return {'common/script_values/sstlab_civil.txt':'\n'.join(values)+'\n',
            'common/scripted_loc/sstlab_civil.txt':'\n'.join(locs)+'\n'}


def civil_files(tag: str) -> dict[str, str]:
    """Return mod-relative files only. Never write a file or modify game state."""
    prefix = _marker(tag)
    def log(op, *fields):
        args = ['[This.'+_loc(k)+']' if k in _KEYS else k for k in fields]
        return 'log = "' + prefix + '|'.join((op, *args)) + '"'
    # Every risk row is followed by an ESTIMATE record, every situation by a
    # TARGET. Adjacent equal anonymous readings cannot collapse into one line.
    planet = (*_PLANET, 'flags')
    situation = []
    for k in _TYPES:
        situation.append('if = { limit = { '+_REVOLT[k]+' } ' +
                         log('SITUATION', k.upper(), 'progress', 'speed', k)+' }')
    event = f"""namespace = sstcv
country_event = {{
    id = sstcv.1
    is_triggered_only = yes
    hide_window = yes
    trigger = {{
        has_country_flag = sstlab_observed
        is_country_type = default
        is_multiplayer = no
        is_ironman = no
    }}
    immediate = {{
        {log('BEGIN', '[GetDate]', '1', 'actual', 'deficit', 'states', 'risks', 'situations')}
        every_owned_colony = {{
            limit = {{ {_RISK} }}
            {log('RISK', *planet)}
            if = {{
                limit = {{ {_POTENTIAL} }}
                {log('ESTIMATE', 'estimate')}
            }}
            else = {{ {log('ESTIMATE', 'NA')} }}
        }}
        every_situation = {{
            limit = {{ {_ANY} }}
            {situation[0]}
            {situation[1]}
            if = {{
                limit = {{ exists = target.owner target.owner = {{ is_same_value = root }} }}
                target = {{ {log('TARGET', *planet)} }}
            }}
            else = {{ {log('TARGET', 'NA')} }}
        }}
        {log('END', '[GetDate]')}
    }}
}}
"""
    return _numeric() | {'events/sstlab_civil.txt': event,
                         'common/on_actions/sstlab_civil.txt':
                         'on_monthly_pulse_country = { events = { sstcv.1 } }\n'}


def _require(ok):
    if not ok:
        raise CivilError('Invalid civil record or incomplete coverage')


def _date(token):
    try:
        return _attrition_date(token)
    except ValueError:
        raise CivilError('Invalid civil date') from None


def _number(token, *, optional=False):
    if optional and token == '?':
        return None
    _require(re.fullmatch(r'[+-]?[0-9]{1,12}(?:\.[0-9]{1,9})?', token))
    value = float(token)
    return int(value) if value.is_integer() else value


def _unsigned(token):
    n = _number(token)
    _require(type(n) is int and n > 0)
    return n


def _bits(token, key):
    keys = _MASKS[key]
    n = _unsigned(token)
    _require(n >> len(keys) == 1)
    return {k: bool(n & (1 << i)) for i, k in enumerate(keys)}


def _planet(args):
    _require(len(args) == len(_PLANET)+1)
    row = {k: _number(v, optional=True) for k, v in zip(_PLANET, args)}
    for k in ('pop_amount', 'num_unemployed', 'garrison_strength'):
        _require(row[k] is None or row[k] >= 0)
    _require(row['stability'] is None or 0 <= row['stability'] <= 100)
    row.update(_bits(args[-1], 'flags'))
    row['unknown'] = [k for k in _PLANET if row[k] is None]
    return row


def _estimate(row, month, token):
    value = None if token == 'NA' else _number(token, optional=True)
    if token != 'NA':
        _require(not any(month[k] for k in _MASKS['states']))
        _require(row['controller_is_owner'] and not any(
            row[k] for k in ('owner_change', 'recent_attempt', 'ground_combat', 'bombardment')))
        _require(row['stability'] is None or row['stability'] < 25)
        _require(row['pop_amount'] is None or row['pop_amount'] >= 1000)
    row['estimate'] = value
    row['estimate_status'] = 'inapplicable' if token == 'NA' else 'unknown' if value is None else 'read'
    row['positive_pressure'] = None if value is None else value > 0


def _day(stamp):
    y, m, d = map(int, stamp.split('.'))
    return (12*y + m)*30 + d


def parse_civil(text: str, tag: str) -> list[dict]:
    """Read strictly consecutive pulses. Missing tag returns [] and proves nothing.

    monthly_progress is the native cached last monthly tick, not a forecast.
    None denotes unavailable readings, not zero. No timer expiry or hidden
    event queue is observed. An empty risk list describes only the broad screen.
    """
    if not isinstance(text, str):
        raise CivilError('Expected decoded game log')
    prefix = _marker(tag)
    out, current, pending = [], None, None
    for line in text.lstrip('\ufeff').splitlines():
        if prefix not in line:
            continue
        head, _, raw = line.partition(prefix)
        _require(len(head) <= 700 and len(raw) <= 256 and line.count('SST_CIVIL|') == 1)
        header = _HEADER.fullmatch(head.strip())
        _require(header)
        op, *fields = raw.strip().split('|')
        if op == 'BEGIN':
            _require(current is None and len(fields) == 7 and fields[1] == '1')
            stamp = _date(fields[0])
            _require(not out or _day(stamp) - _day(out[-1]['date']) == 30)
            n, s = _unsigned(fields[5])-1, _unsigned(fields[6])-1
            current = dict(date=stamp, actual_deficit=_bits(fields[2], 'actual'),
                           deficit=_bits(fields[3], 'deficit'), **_bits(fields[4], 'states'),
                           risks=[], situations=[])
        _require(current is not None and (not header[1] or _date(header[1]) == current['date']))
        if op == 'BEGIN':
            continue
        _require(pending is None or op == pending)
        risks, situations = current['risks'], current['situations']
        if op == 'RISK':
            _require(len(risks) < n and not situations)
            reading = _planet(fields)
            _require(reading['pop_amount'] != 0)
            _require(reading['stability'] is None or reading['stability'] < 40 or
                     reading['unrest_timer'] or reading['join_revolt'])
            risks.append(reading)
            pending = 'ESTIMATE'
        elif op == 'ESTIMATE':
            _require(pending == op and len(fields) == 1)
            _estimate(risks[-1], current, fields[0])
            pending = None
        elif op == 'SITUATION':
            _require(len(risks) == n and len(situations) < s and len(fields) == 4)
            k = fields[0].lower()
            _require(k in _TYPES and fields[0] == k.upper())
            options = [a for a, yes in _bits(fields[3], k).items() if yes]
            _require(len(options) <= 1)
            situations.append(dict(type=k, progress=_number(fields[1], optional=True),
                                   monthly_progress=_number(fields[2], optional=True),
                                   approach=options[0] if options else None))
            pending = 'TARGET'
        elif op == 'TARGET':
            _require(pending == op)
            row = situations[-1]
            row['target'] = None if fields == ['NA'] else _planet(fields)
            row['unknown'] = [key for key, value in row.items() if value is None]
            pending = None
        elif op == 'END':
            _require(len(fields) == 1 and _date(fields[0]) == current['date'])
            _require(len(risks) == n and len(situations) == s)
            for k in _TYPES:
                _require(current[k+'_revolt'] == any(row['type'] == k for row in situations))
            out.append(current)
            current = None
        else:
            raise CivilError('Unknown civil record')
    _require(current is None)
    return out
