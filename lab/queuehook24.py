"""Read-only 4.6.2 fallback for panel17 profiles without monthly saves.

Add files(tag, plan['panel']) to the observer before fingerprinting the mod.
The first sample is the next monthly pulse after the panel flags are set.
Use queues24 for actual queue capacity, order identity and progress.
"""
import re

from . import panel17, program, progress


_COUNTS = ('shipyard', 'shipyard_including_construction', 'orbital_ring_shipyard',
           'orbital_ring_shipyard_including_construction', 'colonies_building',
           'num_buildings', 'num_districts', *(f'mega_shipyard_{v}' for v in progress._MEGA))
_ACTIONS = ('ship_built', *(kind + '_' + change for kind in ('district', 'building')
                           for change in ('queued', 'unqueued', 'complete')))
_GATE = 'is_multiplayer = no is_ironman = no'
_PREFIX = 'SSTQ24|'


def _roster(tag, panel):
    if not isinstance(tag, str) or not re.fullmatch('[a-z][a-z0-9_]{0,39}', tag):
        raise ValueError('invalid tag')
    countries = {key: row['country_id'] for key, row in panel17.entries(tag, panel).items()}
    if not countries or len(set(countries.values())) != len(countries):
        raise ValueError('missing or duplicate panel country')
    return countries


def files(tag, panel):
    """Return independent mod-relative script strings. No mutation of the campaign."""
    roster = _roster(tag, panel)
    values, loc, fields = [], [], []
    for i, key in enumerate(_COUNTS):
        name, label = 'sstq_sensor_' + str(i), 'GetSstq' + chr(97 + i)
        # Same country-scoped complex triggers as the annual progress probe.
        # Offset by one so a missing scripted value cannot masquerade as zero.
        values.append(name + ' = { base = 1 ' + progress._VALUES[key] + ' }')
        loc.append('defined_text = { name = ' + label + ' value = value:' + name + ' }')
        fields.append('[This.' + label + ']')

    events = ['namespace = sstqobs']
    hooks = []
    for i, action in enumerate(('pulse', *_ACTIONS), 1):
        token = 'sstqobs.' + str(i)
        pulse = action == 'pulse'
        hook = 'monthly_pulse_country' if pulse else action
        hooks.append('on_' + hook + ' = { events = { ' + token + ' } }')
        scope = 'country' if pulse else ('ship' if action == 'ship_built' else 'carrier')
        tail = '|' + '|'.join(fields) if pulse else ''
        body = '\n'.join('if = { limit = { has_country_flag = sstpanel_' + key +
                         ' } log = "' + _PREFIX + key + '|[GetDate]|' + action + tail + '" }'
                         for key in roster)
        if not pulse:
            body = 'if = { limit = { exists = owner } owner = { ' + body + ' } }'
        events.append(scope + '_event = {\n id = ' + token +
                      '\n is_triggered_only = yes\n hide_window = yes\n trigger = { ' + _GATE +
                      ' }\n immediate = {\n' + body + '\n }\n}')
    return {'events/sstqobs.txt': '\n'.join(events),
            'common/on_actions/sstqobs.txt': '\n'.join(hooks),
            'common/script_values/sstqobs.txt': '\n'.join(values),
            'common/scripted_loc/sstqobs.txt': '\n'.join(loc)}


def parse(text, plan):
    """Validate a finished run. Unqueued events do not prove cancellation."""
    roster = _roster(plan['run_id'], plan['panel'])
    start, stop = plan['start'], plan['stop']
    expected = [program.date(day) for day in range((start // 30 + 1)*30, stop + 1, 30)]
    if not expected:
        raise ValueError('no scheduled monthly pulse')
    result = {cid: dict(months={}, events=[]) for cid in roster.values()}
    for line in text.splitlines():
        if _PREFIX not in line:
            continue
        header, _, payload = line.partition(_PREFIX)
        if (_PREFIX in payload or len(payload) > 400 or
                not re.search(r'Log effect, file: events[/\\]sstqobs\.txt line: \d+\. $', header)):
            raise ValueError('unexpected telemetry source')
        key, stamp, action, *raw = payload.strip().split('|')
        if key not in roster or not start <= program.day(stamp) <= stop + 1:
            raise ValueError('wrong country or date')
        target = result[roster[key]]
        if action == 'pulse':
            if stamp in target['months'] or len(raw) != len(_COUNTS):
                raise ValueError('duplicate or incomplete pulse')
            counts = {k: progress._counter(v) - 1 for k, v in zip(_COUNTS, raw)}
            if min(counts.values()) < 0:
                raise ValueError('missing scripted value')
            modules = counts['shipyard'] + counts['orbital_ring_shipyard']
            mega = sum(counts['mega_shipyard_' + k] * n
                       for k, n in zip(progress._MEGA, (0, 5, 10, 20, 20)))
            target['months'][stamp] = dict(counts, base_slots=modules+mega, slots=None,
                                           busy=None, available=None, projects=None)
        elif action in _ACTIONS and not raw:
            target['events'].append(dict(date=stamp, kind=action))
        else:
            raise ValueError('invalid action')
    if any(list(row['months']) != expected for row in result.values()):
        raise ValueError('incomplete monthly observations')
    return result
