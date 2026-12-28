"""Short, read-only 4.6.2 experiments. Never treat a completion as a payment.

Schedule sstord.1 once a day after the opening country flag is set. The
observer supplies stock/net localization. On-actions are independent of the
sampling instant and can fire more than once on the same date.
"""
from __future__ import annotations
import re
from . import observer, progress

RESOURCES = ('minerals', 'energy', 'alloys', 'unity', 'food', 'consumer_goods', 'influence')
_SIZES = ('science', 'constructor', 'colonizer', 'mining_station', 'research_station',
          'starbase_outpost', *progress._SHIP_SIZES)
# 4.6.2 advertises build_space_station_order in triggers.log but rejects it
# when scripts load. Starbase work is reported through is_constructing.
_ORDERS = ('build_orbital_station_order',
           'survey_planet_order', 'research_anomaly_order', 'move_to_system_point_order',
           'orbit_planet_order', 'colonize_planet_order', 'build_megastructure_fleet_order')
_WORKS = ('mining_station', 'research_station', 'starbase', 'megastructure')
_LEADERS = ('scientist', 'commander', 'official')
_GATE = 'is_multiplayer = no is_ironman = no has_country_flag = sstlab_observed'
_SOURCE = re.compile(
    r'\[\d{2}:\d{2}:\d{2}\]\[[A-Za-z0-9_]+\.cpp:\d+\]: '
    r'\[(\d{4}\.\d{1,2}\.\d{1,2})\] Log effect, file: '
    r'events[/\\]sstlab_orders\.txt line: \d+\.')


def _counts():
    def count(what, params):
        return ('complex_trigger_modifier = { trigger = '+what+
                ' parameters = { '+params+' } mode = add }')
    def ships(test):
        return count('count_owned_ship', 'limit = { '+test+' }')
    defs = {k:'add = trigger:'+k for k in ('num_owned_leaders', 'num_starbases', 'num_fleets')}
    for k in _SIZES[:5] + ('corvette',):
        defs[k] = ships('is_ship_size = '+k)
    for k in _WORKS:
        defs['constructing_'+k] = ships('is_ship_size = constructor is_constructing = '+k)
    for k in _ORDERS:
        defs[k] = ships('has_fleet_order = '+k)
    defs['buildings'] = count('num_buildings','type = any in_construction = no')
    defs['building_colonies'] = count('count_owned_colony','limit = { has_building_construction = yes }')
    defs['districts'] = count('num_districts','type = any')
    for category, keys in [('modules', ('shipyard', 'anchorage')),
                           ('buildings', ('crew_quarters', 'hydroponics_bay', 'resource_silo'))]:
        for key in keys:
            for allow in ('yes','no'):
                name = key+'_including_queue' if allow=='yes' else key
                defs[name] = count('count_starbase_'+category,
                                   'type = '+key+' include_being_constructed = '+allow)
    for deposit in ('d_failing_infrastructure','d_forgotten_civilization','d_decrepit_dwellings'):
        defs['colonies_with_'+deposit] = count('count_owned_colony','limit = { has_deposit = '+deposit+' }')
    return defs


COUNTS = _counts()
_ACTIONS = {
    'ship_order': ('ship', 'has_fleet_order', _ORDERS),
    'ship_built': ('ship', 'is_ship_size', _SIZES),
    'building_mining_station': ('ship', None, ()),
    'building_research_station': ('ship', None, ()),
    'building_starbase_outpost': ('ship', None, ()),
    'entering_system_fleet': ('fleet', None, ()),
    'fleet_enter_orbit': ('fleet', None, ()),
    'leader_hired': ('leader', 'leader_class', _LEADERS),
    'leader_assigned': ('leader', 'leader_class', _LEADERS),
    'blocker_cleared': ('carrier', None, ()),
    'army_recruited': ('carrier', None, ()),
}
for _kind, _keys in [('district',progress._DISTRICTS),('building',progress._BUILDINGS)]:
    for _verb in ('queued','unqueued','complete'):
        _ACTIONS[_kind+'_'+_verb] = ('carrier', 'last_'+_kind+'_changed', _keys)


def _prefix(tag):
    if not isinstance(tag,str) or not re.fullmatch('[a-z][a-z0-9_]{0,39}',tag):
        raise ValueError('Invalid order probe run')
    return 'SSTORD|2|'+tag+'|'


def order_files(tag):
    """Relative paths to add to the private lab observer only."""
    prefix = _prefix(tag)
    hooks, values, loc = [], [], []
    events = ['namespace = sstord']
    def add(scope, token, body):
        gate = _GATE if scope=='country' else 'exists = owner owner = { '+_GATE+' }'
        events.append(scope+'_event = {\n    id = '+token+
                      '\n    is_triggered_only = yes\n    hide_window = yes\n    trigger = { '+gate+
                      ' }\n    immediate = {\n        '+'\n        '.join(body)+'\n    }\n}')
    def log(payload):
        return 'log = "'+prefix+'[GetDate]|'+payload+'"'
    def label(i):
        a,b = divmod(i,26)
        return 'GetSstord'+chr(97+a)+chr(97+b)
    for i, expr in enumerate(COUNTS.values()):
        name = 'sstord_v'+str(i)
        values.append(name+' = { base = 1 '+expr+' }')
        loc.append('defined_text = { name = '+label(i)+' value = value:'+name+' }')
    rows = [log('BEGIN|[This.scriptval__sstobs_days]')]
    for field in ('stock','net'):
        rows.append(log(field+''.join('|[This.scriptval__sstobs_'+field+'_'+r+']' for r in RESOURCES)))
    for offset in range(0,len(COUNTS),8):
        rows.append(log('C'+str(offset)+''.join('|[This.'+label(i)+']'
                          for i in range(offset,min(offset+8,len(COUNTS))))))
    add('country','sstord.1',rows+[log('END')])
    for n,(action,(scope,trigger,keys)) in enumerate(_ACTIONS.items(),2):
        token = 'sstord.'+str(n)
        hooks.append('on_'+action+' = { events = { '+token+' } }')
        def signal(key):
            return log('ACTION|'+action+'|'+key)
        tests = [(trigger+' = '+k,k) for k in keys]
        if action=='ship_order':
            tests = [('is_ship_size = constructor is_constructing = '+k,'constructing_'+k)
                     for k in _WORKS] + tests
        lines = []
        for condition,key in tests:
            lines.append(('else_if' if lines else 'if')+' = { limit = { '+condition+' } '+signal(key)+' }')
        lines.append('else = { '+signal('other')+' }' if lines else signal('any'))
        add(scope,token,lines)
    return {'events/sstlab_orders.txt':'\n\n'.join(events),
            'common/on_actions/sstlab_orders.txt':'\n'.join(hooks),
            'common/script_values/sstlab_orders.txt':'\n'.join(values),
            'common/scripted_loc/sstlab_orders.txt':'\n'.join(loc)}


def _check(test,message):
    if not test:
        raise ValueError(message)


def parse_orders(text,tag,*,start=None,stop=None):
    """Decode one complete inclusive daily trace and attach actions by date."""
    prefix = _prefix(tag)
    keys = list(COUNTS)
    labels = ['BEGIN','stock','net']+['C'+str(i) for i in range(0,len(keys),8)]+['END']
    result, actions = [], {}
    step, stamped, previous_day = 0, None, -1
    for line in text.splitlines():
        if 'SSTORD|' not in line:
            continue
        index = line.index('SSTORD|')
        source = line[:index].strip()
        payload = line[index:].strip()
        _check(payload.startswith(prefix),'Mixed order runs')
        tokens = payload[len(prefix):].split('|')
        _check(len(tokens)>=2,'Short order row')
        date = observer._date(tokens[0])
        if stamped is None:
            stamped = bool(source)
        _check(stamped==bool(source),'Mixed raw and engine records')
        if stamped:
            match = _SOURCE.fullmatch(source)
            _check(match and observer._date(match[1])==date,'Invalid order source or date')
        y,m,d = map(int,date.split('.'))
        day = (y-2200)*360+(m-1)*30+d-1
        _check(day>=previous_day,'Reordered order trace')
        previous_day = day
        label, values = tokens[1], tokens[2:]
        if label=='ACTION':
            _check(len(values)==2 and values[0] in _ACTIONS,'Unknown action')
            action,detail = values
            valid = set(_ACTIONS[action][2])
            if action=='ship_order':
                valid.update('constructing_'+k for k in _WORKS)
            valid.add('other' if valid else 'any')
            _check(detail in valid,'Unknown action detail')
            actions.setdefault(day,[]).append(dict(action=action,detail=detail))
            continue
        _check(label==labels[step],'Incomplete or repeated daily record')
        numbers = [observer._number(n) for n in values]
        if not step:
            _check(numbers==[day] and (not result or result[-1]['days_passed']+1==day),'Invalid daily calendar')
            frame = dict(date=date,days_passed=day,counts={})
        else:
            _check(frame['date']==date,'Mismatched daily record')
            if label in ('stock','net'):
                frame[label] = dict(zip(RESOURCES,numbers,strict=True))
            elif label.startswith('C'):
                offset = int(label[1:])
                for key,n in zip(keys[offset:offset+8],numbers,strict=True):
                    _check(n.is_integer() and n>=1,'Invalid order count')
                    frame['counts'][key] = int(n)-1
            else:
                _check(not numbers,'Invalid end of order record')
                result.append(frame)
        step = (step+1)%len(labels)
    _check(result and step==0,'Missing or truncated order records')
    _check(start is None or result[0]['days_passed']==start,'Wrong order start')
    _check(stop is None or result[-1]['days_passed']==stop,'Wrong order end')
    for frame in result:
        frame['signals'] = actions.pop(frame['days_passed'],[])
    _check(not actions,'Action outside recorded interval')
    return result


def changes(samples):
    """Report observed changes only. Monthly settlement is not subtracted here."""
    rows=[]
    for i,frame in enumerate(samples):
        def delta(field):
            if not i:
                return {}
            before = samples[i-1][field]
            return {k:round(x-before[k],6) for k,x in frame[field].items() if x!=before[k]}
        stock,counts = delta('stock'),delta('counts')
        if stock or counts or frame['signals']:
            rows.append(dict(date=frame['date'],days_passed=frame['days_passed'],
                             stock_delta=stock,count_delta=counts,signals=frame['signals']))
    return rows
