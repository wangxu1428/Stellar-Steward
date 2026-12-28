"""Verify paired wall-time exports from equal-calendar six-arm lab trials."""
import csv
from collections import defaultdict
import json
from pathlib import Path
from statistics import median


COLUMNS = ['pair', 'month', 'A_day1_us', 'B_day1_us', 'A_day2_us', 'B_day2_us',
           'A_month_us', 'B_month_us']


def export(folder, first, stop, target):
    """Build a small comparison file from verified monthly lab capture manifests."""
    from . import pulse46
    identity = None
    rows = []
    for pair in (1, 2, 3):
        arms = []
        for arm in 'AB':
            tag = arm + '2' + str(pair)
            path = folder / tag
            info = json.loads((path / 'session.json').read_bytes())
            if (info['tag'] != tag or info['closure'] != 'closed' or info['autosave'] != 2
                    or len(info['saves']) != 24):
                raise ValueError('unverified monthly run')
            key = info['build'], info['seed'], info['flags']
            if identity is not None and key != identity:
                raise ValueError('different build, seed or flags')
            identity = key
            arms.append(pulse46.run(path, first, stop))
        if len(arms[0]) != 23:
            raise ValueError('expected 23 complete months')
        for x, y in zip(*arms, strict=True):
            if not x['saved'] or not y['saved'] or x['month'] != y['month']:
                raise ValueError('different save cadence or calendar')
            rows.append([pair, x['month'], *[round(r[k] * 1000)
                         for k in ('day1', 'day2', 'total') for r in (x, y)]])
    with target.open('x', encoding='utf-8', newline='') as fh:
        writer = csv.writer(fh)
        writer.writerow(COLUMNS)
        writer.writerows(rows)


def summarize(lines):
    table = csv.DictReader(lines, strict=True)
    expected = COLUMNS
    if table.fieldnames != expected:
        raise ValueError('unexpected paired columns')
    groups = defaultdict(dict)
    for row in table:
        if None in row or None in row.values():
            raise ValueError('wrong column count')
        pair = int(row['pair'])
        y, m, d = map(int, row['month'].split('.'))
        if d != 1 or not 1 <= m <= 12 or row['month'] != f'{y:04d}.{m:02d}.01':
            raise ValueError('not a month boundary')
        month = y * 12 + m - 1
        if month in groups[pair]:
            raise ValueError('duplicate month')
        a, b, c, e, x, z = (int(row[k]) for k in expected[2:])
        if min(a, b, c, e, x, z) <= 0 or x < a+c or z < b+e:
            raise ValueError('inconsistent elapsed time')
        groups[pair][month] = (a-b, c-e, x-z)
    if set(groups) != {1, 2, 3}:
        raise ValueError('expected three pairs')
    lo = min(groups[1])
    if any(sorted(g) != list(range(lo, lo+23)) for g in groups.values()):
        raise ValueError('calendar mismatch')
    rows = [r for g in groups.values() for r in g.values()]
    return [len(rows), sum(a > 0 for a, _, _ in rows),
            median(a for a, _, _ in rows), median(b for _, b, _ in rows),
            sum(t for _, _, t in rows)]


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('file', type=Path)
    parser.add_argument('--capture', nargs=3, metavar=('ROOT', 'FIRST', 'STOP'))
    args = parser.parse_args()
    if args.capture:
        root, first, stop = args.capture
        export(Path(root), first, stop, args.file)
    with args.file.open(encoding='utf-8', newline='') as fh:
        print(*summarize(fh))
