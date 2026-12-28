"""State-only dataset for resumed lab games. Never substitutes for archive24."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from . import observer, panel17, reconcile
from .program import date, day


def calendar(first, last):
    lo, hi = day(first), day(last)
    if lo % 30 or hi % 30 or hi <= lo:
        raise ValueError('need at least two monthly pulses, inclusive')
    return [date(i) for i in range(lo, hi + 1, 30)]


def checkpoints(saves, autosave, first, last):
    """Validate a capture manifest after archive24 validated each stored game."""
    stride = {2: 1, 3: 3}[autosave]
    expected = {'autosave_' + s + '.sav' for s in calendar(first, last)
                if day(s) // 30 % stride == 0}
    if not expected or set(saves) != expected or any(
            not re.fullmatch('[0-9a-f]{64}', pair[1]) for pair in saves.values()):
        raise ValueError('inconsistent checkpoint schedule or digest')


def read(text, plan, first, last):
    dates = calendar(first, last)
    roster = panel17.entries(plan['run_id'], plan['panel'])
    player, = [key for key, item in roster.items() if item['player']]
    sources = {key: [] for key in roster}
    streams = {name: [] for name in ('SSTROW|', 'SSTALT|', 'SSTOBS|')}
    for line in text.splitlines():
        for name, records in streams.items():
            if name in line:
                if sum(line.count(prefix) for prefix in streams) != 1:
                    raise ValueError('merged log line')
                records.append(line.split(name, 1)[1])
    if streams['SSTROW|'] != streams['SSTALT|']:
        raise ValueError('missing or divergent mirror')
    for record in streams['SSTROW|']:
        _, key, _ = record.split('|', 2)
        if key not in sources:
            raise ValueError('unplanned empire')
        sources[key].append(record)

    def parse(key, records):
        lines = '\n'.join('SSTOBS|' + s for s in records)
        frames = reconcile.validate_snapshots(observer.parse_log(lines, key), key)
        if [x['date'] for x in frames] != dates or any(x['source'] != 'pulse' for x in frames):
            raise ValueError('incomplete monthly pulses')
        return frames

    result = {key: parse(key, rows) for key, rows in sources.items()}
    if result[player] != parse(plan['run_id'], streams['SSTOBS|']):
        raise ValueError('independent player ledger disagrees')
    return result


def export(folder, plan, first, last, destination):
    session = json.loads((folder / 'session.json').read_bytes())
    checkpoints(session['saves'], session['autosave'], first, last)
    if not re.fullmatch('[0-9a-f]{64}', session['seed']):
        raise ValueError('missing campaign grouping key')
    raw = (folder / 'game.log').read_bytes()
    panel = read(raw.decode('utf-8-sig'), plan, first, last)
    provenance = dict(kind='state_only', split_group=session['seed'], build=session['build'],
                      source_sha256=hashlib.sha256(raw).hexdigest(), run=session['tag'])
    lines = []
    for key, frames in panel.items():
        for frame in frames:
            save = session['saves'].get('autosave_' + frame['date'] + '.sav')
            record = dict(provenance, empire=key, state=frame,
                          same_date_archive_sha256=save[1] if save else None)
            lines.append(json.dumps(record, sort_keys=True, allow_nan=False))
    with destination.open('x', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return len(lines)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('folder', type=Path)
    p.add_argument('plan', type=Path)
    p.add_argument('first')
    p.add_argument('last')
    p.add_argument('destination', type=Path)
    args = p.parse_args()
    print(export(args.folder, json.loads(args.plan.read_bytes()), args.first, args.last, args.destination))
