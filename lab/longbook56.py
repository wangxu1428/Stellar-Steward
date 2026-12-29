"""Independent monthly trade and market depth export for ga25dr."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import numpy as np
from . import marketdepth56, windows56
from .forensic56 import source

NAMES = marketdepth56.NAMES
TAG = 'ga25dr'
MONTHS = 480


def _month_date(i):
    n = 2220 * 12 + i + 1
    return f'{n // 12}.{n % 12 + 1:02d}.01'


def _rows(raw, prefix, ids):
    marker = prefix + b'|1|' + TAG.encode() + b'_c'
    current, result = {}, {}
    ids = list(ids)
    for line in raw.splitlines():
        if marker not in line:
            continue
        tail = line.split(marker, 1)[1]
        if tail.startswith(b'|'):
            tail = tail[1:]
        seat, mode, payload = tail.split(b'|', 2)
        if mode == b'manual':
            continue
        if mode != b'pulse':
            raise ValueError('unknown log channel')
        seat = int(seat)
        if not 0 <= seat < len(ids):
            raise ValueError('log seat outside roster')
        cid = ids[seat]
        f = payload.decode().split('|')
        if f[0] == 'BEGIN':
            if seat in current:
                raise ValueError('nested pulse')
            current[seat] = (windows56.month(f[1]), {})
        elif seat not in current:
            if prefix == b'SSTALT':
                continue
            raise ValueError('orphan pulse')
        elif f[0] == 'R' and f[1] in NAMES:
            date, values = current[seat]
            nums = [-1 if x == 'NA' else marketdepth56.fixed(x) for x in f[2:6]]
            if (f[1] in values or len(nums) != 4 or
                    (nums[2] >= 0 and nums[3] >= 0 and nums[1] != nums[2] - nums[3])):
                raise ValueError('duplicate or invalid resource record')
            values[f[1]] = tuple(nums[:2])
        elif f[0] == 'END':
            date, values = current.pop(seat)
            key = (date, cid)
            if key in result:
                raise ValueError('duplicate pulse')
            result[key] = values
    if current:
        raise ValueError('open pulse')
    return result


def _merge(primary, backup):
    merged = {}
    for key, a in primary.items():
        b = backup.get(key, {})
        if any(k in b and b[k] != v for k, v in a.items()):
            raise ValueError('primary/backup conflict')
        row = dict(b)
        row.update(a)
        if set(row) != set(NAMES):
            raise ValueError('incomplete primary/backup row')
        merged[key] = row
    return merged, len(backup.keys() - primary.keys())


def _checkpoint(path, digest, date, ids):
    return marketdepth56.read_market(source((path, digest, date)), ids,
                                     first=(date == '2220.01.01'))


def export(node, checks, long, out):
    node, checks, long, out = map(Path, (node, checks, long, out))
    panel_ids = windows56.roster(node, TAG)
    ids = sorted(panel_ids)
    if len(ids) != 11 or len(set(ids)) != 11:
        raise ValueError('expected eleven ga25dr seats')
    months = json.loads((checks / 'ga25dr-months25.json').read_bytes())['months']
    if not months or months[-1].get('date') != '2220.01.01':
        raise ValueError('2220 anchor missing')
    anchors = [(months[-1]['date'], months[-1]['digest'])]
    anchors += [(f'{y}.01.01', None) for y in (2230, 2240, 2250, 2260)]
    cp = []
    for date, digest in anchors:
        p = (node / 'profiles' / TAG / 'monthly' / ('autosave_' + date + '.sav')
             if digest else long / 'snapshots' / ('autosave_' + date + '.sav'))
        cp.append(_checkpoint(p, digest or sha256(p.read_bytes()).hexdigest(), date, ids))
    if any(x.shape != (11, 3, 11) for x in cp):
        raise ValueError('checkpoint shape')

    raw = (long / 'game.log').read_bytes()
    primary = _rows(raw, b'SSTROW', panel_ids)
    backup = _rows(raw, b'SSTALT', panel_ids)
    rows, skipped_alt = _merge(primary, backup)
    prices = marketdepth56.quotes(raw.decode('utf-8'), TAG)
    if any(not 0 <= seat < len(panel_ids) for seat, _, _ in prices):
        raise ValueError('quote seat outside roster')
    prices = {(panel_ids[seat], date, name): value
              for (seat, date, name), value in prices.items()}
    quotes = np.full((MONTHS, 11, 22), -1, dtype=np.int64)
    stock = np.full((MONTHS, 11, 11), -1, dtype=np.int64)
    net = np.full_like(stock, -1)
    active = np.zeros((MONTHS, 11), dtype=np.bool_)
    seen = {}
    for (date, cid), row in rows.items():
        i = date - 2220 * 12 - 1
        if not 0 <= i < MONTHS:
            continue
        j = ids.index(cid)
        active[i, j] = True
        seen.setdefault(cid, []).append(i)
        for k, name in enumerate(NAMES):
            stock[i, j, k], net[i, j, k] = row[name]
            buy, sell = prices.get((cid, _month_date(i), name), (-1, -1))
            quotes[i, j, k], quotes[i, j, k + 11] = buy, sell
    for positions in seen.values():
        if len(positions) != positions[-1] - positions[0] + 1:
            raise ValueError('monthly gap before country exit')

    out.mkdir(parents=True, exist_ok=True)
    buf = BytesIO()
    cp_array = np.stack(cp).astype(np.int64, copy=False)
    np.savez(buf, quotes=quotes, stock=stock, net=net, active=active,
             checkpoints=cp_array)
    payload = buf.getvalue()
    windows56.write(out / 'longbook.npz', payload)
    meta = dict(tag=TAG, ids=ids, names=list(NAMES),
                shapes={'quotes': list(quotes.shape), 'stock': list(stock.shape),
                        'net': list(net.shape), 'active': list(active.shape),
                        'checkpoints': list(cp_array.shape)},
                digest=sha256(payload).hexdigest(),
                log_digest=sha256(raw).hexdigest(), skipped_alt=skipped_alt)
    windows56.write(out / 'longbook.json', json.dumps(meta, indent=2).encode())


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser()
    for key in ('node', 'checks', 'long', 'out'):
        p.add_argument(key, type=Path)
    export(**vars(p.parse_args()))
