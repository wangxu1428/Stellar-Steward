"""Read canonical 4.6.2 construction queues without inferring order outcomes.

Slots count the simultaneous capacity of all ship queues owned by a country.
Civilian ships also occupy those lanes. Occupied means a non-disabled front
position with positive, unfinished progress, not a measured production rate.
"""
from decimal import Decimal
import re


_ROW = re.compile(r'^\t{3}(\d+)=(?:none|\n\t{3}\{\n((?:\t{4}[^\n]*\n)*)\t{3}\})\n', re.M)
_FIELD = re.compile(r'^\t{4}(\w+)=([^\n]*)$', re.M)
_METRICS = ('slots', 'busy', 'available', 'disabled')


def _table(body, name):
    header = '\t\t' + name + '=\n\t\t{\n'
    start = body.find(header)
    stop = body.find('\n\t\t}\n', start + len(header) - 1)
    if start < 0 or stop < 0:
        raise ValueError('missing ' + name)
    pos = start + len(header)
    seen = set()
    while pos < stop:
        match = _ROW.match(body, pos)
        if match is None:
            raise ValueError('malformed ' + name)
        key = int(match[1])
        if key in seen:
            raise ValueError('duplicate ' + name)
        seen.add(key)
        pos = match.end()
        if match[2] is not None:
            yield key, match[2]


def _fields(row):
    fields = _FIELD.findall(row)
    data = dict(fields)
    if len(data) != len(fields):
        raise ValueError('duplicate queue field')
    return data


def _number(data, key):
    if key not in data:
        return None
    value = Decimal(data[key])
    if not value.is_finite() or value < 0 or value > 10**12:
        raise ValueError('invalid ' + key)
    return float(value)


def _project(key, body, queue, kind, index, limit, disabled):
    fields = _fields(body)
    if int(fields['queue']) != queue:
        raise ValueError('item references a different queue')
    kinds = [k.removeprefix('buildable_') for k in fields if k.startswith('buildable_')]
    if len(kinds) != 1:
        raise ValueError('ambiguous buildable')
    subject = re.search(r'^\t{5}(?:\w+)="([^"\n]+)"$|^\t{6}design=(\d+)$', body, re.M)
    progress = _number(fields, 'progress')
    needed = _number(fields, 'progress_needed')
    state = None
    if disabled:
        state = 'disabled'
    elif limit is not None:
        if index >= limit:
            state = 'queued'
        elif progress is not None and needed is not None and 0 < progress < needed:
            state = 'active'
    return dict(id=key, queue=queue, queue_type=kind, position=index, kind=kinds[0],
                subject=(subject[1] or subject[2]) if subject else None,
                payer=int(fields['paying_country']) if 'paying_country' in fields else None,
                progress=progress, needed=needed, state=state)


def read(text, countries):
    """Extract one construction section for all requested owners in one pass."""
    if 'v4.6.2"' not in text[:80]:
        raise ValueError('unsupported game version')
    wanted = set(countries)
    if any(type(k) is not int or not 0 <= k < 4294967295 for k in wanted):
        raise ValueError('invalid country')
    nl = '\r\n' if '\r\n' in text[:100] else '\n'
    marker = nl + 'construction=' + nl + '{' + nl
    begin = text.find(marker)
    end = text.find(nl + '}' + nl, begin + len(marker))
    if begin < 0 or end < 0:
        raise ValueError('missing construction')
    body = text[begin + len(marker):end+len(nl)].replace('\r', '')
    items = dict(_table(body, 'items'))
    result = {cid: dict.fromkeys(_METRICS, 0) | {'projects': []} for cid in sorted(wanted)}
    present = set()
    for queue, row in _table(body, 'queues'):
        owner = re.search(r'^\t{4}owner=(\d+)$', row, re.M)
        if owner is None:
            raise ValueError('missing queue owner')
        cid = int(owner[1])
        if cid not in wanted:
            continue
        present.add(cid)
        fields = _fields(row)
        kind = fields['type']
        if kind != 'ships' and 'items' not in fields:
            continue
        limit = int(fields['simultaneous']) if 'simultaneous' in fields else None
        if fields.get('disabled', 'no') not in ('yes', 'no') or (limit is not None and limit < 0):
            raise ValueError('invalid queue capacity')
        disabled = fields.get('disabled') == 'yes'
        location = re.search(r'^\t{4}location=\n\t{4}\{\n\t{5}type=2\n\t{5}id=(\d+)\n\t{4}\}$',
                             row, re.M) if kind == 'planet' else None
        report = result[cid]
        in_use = 0
        if 'items' in fields:
            members = re.search(r'^\t{4}items=\n\t{4}\{\n([\d\s]*)\t{4}\}$', row, re.M)
            if not members:
                raise ValueError('malformed member list')
            for index, item in enumerate(members[1].split()):
                key = int(item)
                if key not in items:
                    raise ValueError('missing or repeated item')
                project = _project(key, items.pop(key), queue, kind, index, limit, disabled)
                project['planet_id'] = int(location[1]) if location else None
                report['projects'].append(project)
                if project['state'] is None:
                    in_use = None
                elif in_use is not None and project['state'] == 'active':
                    in_use += 1
        if kind == 'ships':
            free = None if limit is None or in_use is None else limit - in_use
            values = (limit, in_use, 0 if disabled else free, limit if disabled else 0)
            for key, amount in zip(_METRICS, values):
                old = report[key]
                report[key] = None if old is None or amount is None else old + amount
    for cid in wanted - present:
        result[cid] = dict.fromkeys((*_METRICS, 'projects'))
    return result


def diff(before, after):
    """Same-owner observations. Absence alone never distinguishes finish from cancel."""
    def delta(a, b):
        return None if a is None or b is None else float(Decimal(str(b)) - Decimal(str(a)))

    def index(data):
        rows = data['projects']
        by_key = {(x['id'], x['queue'], x['kind'], x['subject']): x for x in rows}
        if len(rows) != len(by_key):
            raise ValueError('ambiguous project identity')
        return by_key

    result = {k: delta(before[k], after[k]) for k in _METRICS}
    if before['projects'] is None or after['projects'] is None:
        return dict(result, appeared=None, disappeared=None, changed=None)
    a, b = index(before), index(after)
    result['appeared'] = [v for k, v in b.items() if k not in a]
    result['disappeared'] = [v for k, v in a.items() if k not in b]
    result['changed'] = [
        dict(id=v['id'], before=a[k], after=v, progress_delta=delta(a[k]['progress'], v['progress']))
        for k, v in b.items() if k in a and a[k] != v]
    return result
