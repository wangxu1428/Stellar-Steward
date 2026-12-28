"""Read colony and occupation snapshots from one decoded 4.6.2 gamestate.

jobs is a screening vector in whole groups of 100. Its first component counts
civilian assignments only, never productive maintenance drones. The other two
are bounded mineral and foundry vacancies. Sum complete groups per colony.
local_pairs additionally requires supply and demand on the same world.
Neither vector establishes species eligibility or permission to resettle.
"""
from collections import Counter
import re

from .ends18 import _indices
from .order_save16 import _block, _num, _records, _require
from .staffing18 import _job, _value


_ROLES = (('miner', 'mining_drone'), ('foundry', 'fabricator'))


def _sum(values):
    values = list(values)
    return None if None in values else sum(values)


def _index(text):
    # Scan top-level sections once for the entire panel, never per empire.
    idx = {}
    for match in re.finditer(r'^(country|colony|pop_jobs|pop_groups|planets)=\n\{\n', text, re.M):
        name = match[1]
        _require(name not in idx, 'duplicate ' + name)
        end = text.find('\n}\n', match.end() - 1)
        if end == -1 and text.endswith('\n}'):
            end = len(text) - 2
        _require(end >= match.end() - 1, 'unfinished ' + name)
        body = text[match.end():end+1]
        if name == 'planets':
            locations = {}
            for number, planet in _records(_block(body, 'planet', 1), 2).items():
                cid = _value(planet, 'colony', 3, optional=True)
                if cid not in (None, 4294967295):
                    _require(cid not in locations, 'duplicate colony location')
                    locations[cid] = number, _value(planet, 'owner', 3, optional=True)
            idx[name] = locations
        else:
            idx[name] = _records(body, 1)
    return idx


def _planet(idx, cid, owner, capital):
    number, recorded = idx.get('planets', {}).get(cid, (None, None))
    planet = dict(colony_id=cid, planet_id=number,
                  is_capital=cid == capital if capital is not None else None,
                  civilian=None, reported_civilian=None, by_kind=None,
                  jobs=[None]*3, local_pairs=[None]*2)
    colony = idx.get('colony', {}).get(cid)
    if recorded is None or colony is None:
        return planet
    _require(recorded == owner, 'colony owner')
    if not all('\t\t'+k+'=\n' in colony for k in ('pop_groups', 'pop_jobs')):
        return planet
    planet['reported_civilian'] = _value(colony, 'civilian', optional=True)
    sizes = {}
    for gid in _indices(colony, 'pop_groups'):
        row = idx.get('pop_groups', {}).get(gid)
        if row is None:
            return planet
        _require(_num(row, 'planet', 2) == cid, 'population on wrong colony')
        sizes[gid] = _num(row, 'size', 2)
    population = _value(colony, 'num_pops', optional=True)
    if population is None:
        return planet
    _require(sum(sizes.values()) == population, 'population conservation')
    assigned = Counter()
    kinds = {}
    for jid in _indices(colony, 'pop_jobs'):
        row = idx.get('pop_jobs', {}).get(jid)
        if row is None:
            return planet
        # Omitted workforce metrics are not zero. Reuse staffing18's native
        # unknown sentinel while still validating the assigned population.
        for field in ('workforce_limit', 'max_workforce', 'workforce',
                      'automated_workforce', 'automated_workforce_limit'):
            if '\t\t' + field + '=' not in row:
                row += '\t\t' + field + '=-1\n'
        job = _job(row, cid)
        assigned.update(job['groups'])
        kind = kinds.setdefault(job['kind'], dict(assigned=0, vacancy_upper=0))
        kind['assigned'] += job['assigned']
        vacancy = job['vacancy_upper'] if job['bounded'] and not job['unknown'] else None
        kind['vacancy_upper'] = _sum((kind['vacancy_upper'], vacancy))
    _require(all(g in sizes and count <= sizes[g] for g, count in assigned.items()),
             'population overassignment')
    if sum(assigned.values()) != population:
        # An unreconciled group could change occupancy; do not call it idle.
        return planet
    planet['by_kind'] = kinds
    civilian = kinds.get('civilian', {}).get('assigned')
    planet['civilian'] = civilian
    available = None
    if (civilian is not None and 'maintenance_drone' not in kinds
            and planet['reported_civilian'] in (None, civilian)):
        available = civilian // 100
    jobs = [available]
    for roles in _ROLES:
        # An exhaustive roster with no corresponding role has no such slot.
        total = _sum(kinds[k]['vacancy_upper'] for k in roles if k in kinds)
        jobs.append(None if total is None else int(total // 100))
    planet['jobs'] = jobs
    planet['local_pairs'] = [None if None in (available, v) else min(available, v)
                             for v in jobs[1:]]
    return planet


def read(text, countries):
    """Return one JSON-compatible snapshot per requested numeric country ID."""
    ids = list(countries)
    _require(all(type(x) is int and 0 <= x < 4294967295 for x in ids)
             and len(set(ids)) == len(ids), 'country IDs')
    idx = _index(text.replace('\r\n', '\n'))
    results = {}
    for key in ids:
        row = idx.get('country', {}).get(key)
        result = dict(country_id=key, jobs=[None]*3, local_pairs=[None]*2, planets=None)
        results[key] = result
        if row is None or '\t\towned_planets=\n' not in row:
            continue
        capital = _value(row, 'capital', optional=True)
        colonies = _indices(row, 'owned_planets')
        if not colonies:
            continue
        planets = [_planet(idx, cid, key, capital) for cid in colonies]
        result['planets'] = planets
        for field in ('jobs', 'local_pairs'):
            result[field] = [_sum(group) for group in zip(*(p[field] for p in planets))]
    return results


def _delta(a, b):
    return None if a is None or b is None else b - a


def diff(before, after):
    """Amounts use native units, except the two group vectors. No imputation."""
    _require(before['country_id'] == after['country_id'], 'different countries')
    out = {field: [_delta(a, b) for a, b in zip(before[field], after[field])]
           for field in ('jobs', 'local_pairs')}
    if any(state['planets'] is None or any(p['planet_id'] is None for p in state['planets'])
           for state in (before, after)):
        return dict(out, added=None, removed=None, changed=None)
    def index(state):
        return {(p['colony_id'], p['planet_id']): p for p in state['planets']}
    old, new = index(before), index(after)
    changed = []
    for key in sorted(old.keys() & new.keys()):
        a, b = old[key], new[key]
        if a == b:
            continue
        kinds = None
        if a['by_kind'] is not None and b['by_kind'] is not None:
            kinds = {}
            for kind in sorted(a['by_kind'].keys() | b['by_kind'].keys()):
                x, y = a['by_kind'].get(kind), b['by_kind'].get(kind)
                if x != y:
                    kinds[kind] = dict(before=x, after=y)
        changed.append(dict(colony_id=key[0], planet_id=key[1], by_kind=kinds,
                            civilian=_delta(a['civilian'], b['civilian']),
                            jobs=[_delta(x, y) for x, y in zip(a['jobs'], b['jobs'])]))
    return dict(out, added=[new[k] for k in sorted(new.keys() - old.keys())],
                removed=[old[k] for k in sorted(old.keys() - new.keys())], changed=changed)
