"""Offline checkpoint experiment. No running supervisor, ticket or live database.

The journal records replay *input* digests. Both strict recovery paths compare
every committed byte to records regenerated from the three source logs. Preparing
that common input is timed separately. A manifest alone cannot certify history.
"""
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

FIRST = 1000
WIDTH = 16


def observations(profiles):
    from research import replay22
    groups = {}
    for key, value in replay22.observations(profiles)[0]:
        groups.setdefault(key[:2], []).append((key, value))
    if len(groups) != 360:
        raise ValueError('Expected three complete ten-year traces')
    rows = []
    for cohort in sorted(groups):
        items = groups[cohort]
        if len(items) != 11 or len(set(k for k, _ in items)) != 11:
            raise ValueError('Incomplete or duplicate empire month')
        ids, arrays = replay22.pack(sorted(items))
        digest = hashlib.sha256(json.dumps(ids).encode())
        fields = 0
        for key, a in sorted(arrays.items()):
            digest.update(json.dumps([key, a.shape]).encode())
            digest.update(a.astype('<i8', copy=False).tobytes())
            fields += a.size
        rows.append((FIRST+len(rows), fields, digest.digest()))
    return rows


def blocks(rows):
    for i, (idx, fields, digest) in enumerate(rows):
        if idx != FIRST+i or fields <= 0 or len(digest) != 32:
            raise ValueError('Incomplete input sequence')
    result = []
    for i in range(0, len(rows), WIDTH):
        group = rows[i:i+WIDTH]
        result.append((group[0][0], sum(x[1] for x in group), b''.join(x[2] for x in group)))
    return result


def init(db, packed):
    db.execute('PRAGMA synchronous=FULL')
    db.execute('CREATE TABLE results(idx INTEGER PRIMARY KEY, fields INTEGER, payload BLOB)')
    if packed:
        with db:
            db.execute('CREATE TABLE manifest(id INTEGER PRIMARY KEY CHECK(id=1), n INTEGER)')
            db.execute('INSERT INTO manifest VALUES (1,0)')


def record(db, batch):
    """Same INSERT-per-row transaction shape as resident14, with replay digests."""
    with db:
        for row in batch:
            db.execute('INSERT INTO results VALUES (?,?,?)', row)


def aggregate(db):
    n, last, _ = db.execute('SELECT COUNT(*),MAX(idx),SUM(fields) FROM results').fetchone()
    if n and last != FIRST+n-1:
        raise ValueError('Missing row')
    return n


def scan(db, expected):
    n = 0
    for row in db.execute('SELECT idx,fields,payload FROM results ORDER BY idx'):
        if n >= len(expected) or expected[n] != row:
            raise ValueError('Unexpected or corrupted record')
        n += 1
    return n


def append(db, block, i, fault=lambda at: None):
    if block[0] != FIRST+i*WIDTH:
        raise ValueError('Wrong sequence')
    with db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT n FROM manifest').fetchone() != (i,):
            raise ValueError('Stale writer')
        db.execute('INSERT INTO results VALUES (?,?,?)', block)
        fault('data')
        db.execute('UPDATE manifest SET n=? WHERE id=1', (i+1,))
        fault('manifest')
    fault('committed')


def resume(db, expected):
    """Recover only a complete validated prefix, in one read transaction."""
    with db:
        db.execute('BEGIN')
        n = scan(db, expected)
        if db.execute('SELECT n FROM manifest').fetchall() != [(n,)]:
            raise ValueError('Manifest mismatch')
    return n


def corruption_checks(rows):
    expected = blocks(rows)
    results = {}
    for name, query in {
        'missing_first': 'DELETE FROM results WHERE idx=(SELECT MIN(idx) FROM results)',
        'missing_tail': 'DELETE FROM results WHERE idx=(SELECT MAX(idx) FROM results)',
        'digest': 'UPDATE results SET payload=zeroblob(length(payload)) WHERE idx=(SELECT MIN(idx) FROM results)',
        'fields': 'UPDATE results SET fields=fields+1 WHERE idx=(SELECT MIN(idx) FROM results)',
        'manifest': 'UPDATE manifest SET n=n-1',
    }.items():
        with closing(sqlite3.connect(':memory:')) as db:
            init(db, True)
            for i, block in enumerate(expected):
                append(db, block, i)
            with db:
                db.execute(query)
            try:
                resume(db, expected)
            except ValueError:
                results[name] = True
            else:
                raise ArithmeticError('Undetected damage: '+name)
    return results


def _interrupt(path, block, phase):
    # Child only. Exit without Python cleanup to exercise SQLite journal recovery.
    def stop(at):
        if at == phase:
            os._exit(83)
    with closing(sqlite3.connect(path)) as db:
        db.execute('PRAGMA synchronous=FULL')
        db.execute('PRAGMA cache_size=1')
        append(db, block, 1, stop)


def interruptions(directory, expected):
    import multiprocessing
    result = {}
    for phase, want in [('data', 1), ('manifest', 1), ('committed', 2)]:
        path = directory/(phase+'.sqlite')
        with closing(sqlite3.connect(path)) as db:
            init(db, True)
            append(db, expected[0], 0)
        with closing(multiprocessing.get_context('spawn').Process(
                target=_interrupt, args=(path, expected[1], phase))) as child:
            child.start()
            child.join(30)
            if child.exitcode is None:
                child.terminate()
                child.join()
            if child.exitcode != 83:
                raise ArithmeticError('Fault injection failed')
        with closing(sqlite3.connect(path)) as db:
            n = resume(db, expected)
            if n != want:
                raise ArithmeticError('Wrong durable prefix')
            result[phase] = n
            for i in range(n, len(expected)):
                append(db, expected[i], i)
        with closing(sqlite3.connect(path)) as db:
            if resume(db, expected) != len(expected):
                raise ArithmeticError('Incomplete recovery')
    return result


def benchmark(profiles):
    start = perf_counter_ns()
    rows = observations(profiles)
    prepared = (perf_counter_ns()-start)/1e6
    expected = blocks(rows)
    scratch = Path(__file__).resolve().parents[1]/'work/tmp'
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='checkpoint23-', dir=scratch) as owned:
        directory = Path(owned)
        crashes = interruptions(directory, expected)
        damage = corruption_checks(rows)
        write = {'rows': [], 'packed': []}
        read = {'aggregate': [], 'scan': [], 'resume': []}
        for step in range(10):
            for label in ('rows', 'packed')[::1 if step%2 else -1]:
                packed = label == 'packed'
                path = directory/f'{step}-{label}.sqlite'
                with closing(sqlite3.connect(path)) as db:
                    init(db, packed)
                    start = perf_counter_ns()
                    if packed:
                        for i, block in enumerate(blocks(rows)):
                            append(db, block, i)
                    else:
                        for i in range(0, len(rows), WIDTH):
                            record(db, rows[i:i+WIDTH])
                    ms = (perf_counter_ns()-start)/1e6
                    if step >= 2:
                        write[label].append(ms)
                for method in (['resume'] if packed else ['aggregate','scan'][::1 if step%2 else -1]):
                    start = perf_counter_ns()
                    with closing(sqlite3.connect(path)) as db:
                        if method == 'resume':
                            count = resume(db, blocks(rows))
                        elif method == 'aggregate':
                            count = aggregate(db)
                        else:
                            count = scan(db, rows)
                    ms = (perf_counter_ns()-start)/1e6
                    if count != (len(expected) if packed else len(rows)):
                        raise ArithmeticError('Wrong recovered prefix')
                    if step >= 2:
                        read[method].append(ms)
    return dict(months=len(rows), empire_months=11*len(rows), group_width=WIDTH,
                transactions=len(expected), prepare_ms=prepared, recovered_blocks=crashes,
                damage_rejected=damage, write_ms=write, reopen_ms=read,
                median_write_ms={k: median(v) for k,v in write.items()},
                median_reopen_ms={k: median(v) for k,v in read.items()},
                months_per_second={k: len(rows)*1000/median(v) for k,v in write.items()})


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('profiles', type=Path, nargs=3)
    print(json.dumps(benchmark(parser.parse_args().profiles), allow_nan=False))
