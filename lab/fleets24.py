"""Read-only military fleet evidence for the 4.6.2 laboratory."""
import re

from .order_save16 import _block, _num, _one, _records, _require


def hooks():
    """System entry, automatic move completion and ship construction are distinct.

    Localized names are descriptive labels only. They are neither unique IDs
    nor a basis for merging events with save records.
    """
    return {
        'common/on_actions/sst_fleets24.txt': '''on_entering_system_fleet = { events = { sstfleet.1 } }
on_fleet_auto_move_arrival = { events = { sstfleet.2 } }
on_ship_built = { events = { sstfleet.3 } }
''',
        'events/sst_fleets24.txt': '''namespace = sstfleet
fleet_event = {
    id = sstfleet.1
    hide_window = yes
    is_triggered_only = yes
    trigger = {
        is_ship_class = shipclass_military
        exists = from
        exists = owner
        owner = { is_country_type = default }
    }
    immediate = {
        log = "SSTFLEET24|[GetDate]|enter|[Root.Owner.GetName]|[Root.GetName]|[From.GetName]"
    }
}
country_event = {
    id = sstfleet.2
    hide_window = yes
    is_triggered_only = yes
    trigger = {
        is_country_type = default
        exists = from
        from = { is_ship_class = shipclass_military exists = solar_system }
    }
    immediate = {
        log = "SSTFLEET24|[GetDate]|auto|[Root.GetName]|[From.GetName]|[From.System.GetName]"
    }
}
ship_event = {
    id = sstfleet.3
    hide_window = yes
    is_triggered_only = yes
    trigger = {
        is_ship_class = shipclass_military
        exists = owner
        owner = { is_country_type = default }
    }
    immediate = {
        if = {
            limit = { exists = fleet exists = solar_system }
            log = "SSTFLEET24|[GetDate]|built|[Root.Owner.GetName]|[Root.Fleet.GetName]|[Root.Fleet.System.GetName]"
        } else = {
            log = "SSTFLEET24|[GetDate]|built|[Root.Owner.GetName]|?|?"
        }
    }
}
''',
    }


def _day(date):
    _require(re.fullmatch(r'\d+\.\d{2}\.\d{2}', date), 'date')
    year, month, day = map(int, date.split('.'))
    _require(1 <= month <= 12 and 1 <= day <= 30, 'calendar day')
    return (year*12+month)*30+day


def read(text, countries):
    """Read requested owners and military fleet positions from one text save.

    Preserve full object IDs, including generation bits. Use string keys for
    nested maps so a JSON round trip does not change fleet identities.
    """
    text = text.replace('\r\n', '\n')
    _require('v4.6.2"' in text[:80], 'game version')
    date = _one(r'^date=[ \t]*"([\d.]+)"$', text, 'date')
    _day(date)
    countries = list(countries)
    _require(len(set(countries)) == len(countries) and
             all(type(i) is int for i in countries), 'country list')
    stars = {int(k) for k in re.findall(r'^\t(\d+)=\n\t\{', _block(text, 'galactic_object', 0), re.M)}
    _require(stars, 'system list')
    owners, fleets, ships = (_records(_block(text, key, 0), 1)
                              for key in ('country', 'fleet', 'ships'))
    result = {}
    observed = set()
    for cid in countries:
        _require(cid in owners, 'missing country')
        owned = _block(_block(owners[cid], 'fleets_manager', 2), 'owned_fleets', 3)
        ids = re.findall(r'^\t{5}fleet=(\d+)$', owned, re.M)
        _require(len(ids) == owned.count('fleet=') == len(set(ids)), 'owned fleets')
        out = {}
        for fid in ids:
            _require(int(fid) in fleets, 'missing fleet')
            row = fleets[int(fid)]
            if '\t\tship_class=shipclass_military\n' not in row:
                continue
            _require(fid not in observed, 'duplicate fleet owner')
            observed.add(fid)
            movement = _block(row, 'movement_manager', 2)
            state = _one(r'^\t{3}state=(\w+)$', movement, 'movement state')
            current = _num(_block(movement, 'coordinate', 3), 'origin', 4)
            goal = _num(_block(movement, 'target_coordinate', 3), 'origin', 4)
            dates = {}
            for sid in _block(row, 'ships', 2).split():
                _require(sid.isdigit() and int(sid) in ships and sid not in dates, 'fleet members')
                ship = ships[int(sid)]
                _require(_num(ship, 'fleet', 2) == int(fid), 'ship owner fleet')
                stamp = _one(r'^\t{2}construction_date=[ \t]*"([\d.]+)"$', ship, 'build date')
                _day(stamp)
                dates[sid] = stamp
            out[fid] = dict(system=current if current in stars else None,
                            target=goal if state != 'move_idle' and goal in stars else None,
                            state=state, ships=dates)
        result[cid] = dict(country=cid, date=date, fleets=out)
    return result


def diff(before, after):
    """Compare two samples of the same empire, without inferring intervening orders.

    'arrived' means a fleet observed outside its target system is now inside
    that system. It does not prove docking, a particular route or exact ETA.
    Equal endpoints leave intervening movement unknown. Missing objects may
    have merged, transferred or been destroyed. Construction dates identify
    new hulls still observed at the end, not the payer or delivery to a fleet.
    """
    start, end = _day(before['date']), _day(after['date'])
    _require(before['country'] == after['country'] and start < end, 'ordered country samples')
    old, new = before['fleets'], after['fleets']
    out = dict(arrived=[], moved=[], unknown=[], missing=sorted(map(int, old.keys()-new.keys())),
               new_fleets=sorted(map(int, new.keys()-old.keys())), built=[], new_ships_unknown=[])
    for key in sorted(old.keys() & new.keys(), key=int):
        origin, goal, system = old[key]['system'], old[key]['target'], new[key]['system']
        if system is None or origin is None or origin == system:
            kind = 'unknown'
        else:
            kind = 'arrived' if goal == system else 'moved'
        out[kind].append(int(key))
    def members(snapshot):
        return {sid: stamp for f in snapshot.values() for sid, stamp in f['ships'].items()}
    prev, now = members(old), members(new)
    out['missing_ships'] = sorted(map(int, prev.keys()-now.keys()))
    for sid in sorted(now.keys()-prev.keys(), key=int):
        kind = 'built' if start < _day(now[sid]) <= end else 'new_ships_unknown'
        out[kind].append(int(sid))
    return out
