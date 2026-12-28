"""Compare script-value readbacks without changing any source value or rounding the evidence."""
import argparse
from contextlib import closing
import csv
from fractions import Fraction
import json
from pathlib import Path
import sqlite3

from . import runner,values41


def record(db,profile,literals):
    plan,readings,digest=values41.read(profile)
    metadata=json.loads((profile/'probe29.json').read_bytes())
    if (metadata['branch']!='constants' or metadata['build']!=plan['build']
            or metadata['source']!=plan['seed']
            or db.execute('SELECT manifest FROM run').fetchone()[0]!=plan['manifest']):
        raise ValueError('unexpected game, seed or rule set')
    files,rows=values41.compile_values(db,literals)
    if rows!=plan['rows']:
        raise ValueError("different probe definition")
    for key,body in files.items():
        if (profile/'mod/stellar_steward_observer'/key).read_text('utf8')!=body+'\n':
            raise ValueError('modified experiment')
    errors=(profile/'logs/error.log').read_text('utf8',errors='replace').splitlines()
    if any('ssnum' in s or 'ssprobe' in s for s in errors):
        raise ValueError('probe errors in native log')
    for i,(fid,n,_,atom,kind) in enumerate(rows):
        if kind=='control':
            x=None
        elif kind=='literal':
            x=Fraction(atom)
        else:
            x=Fraction(db.execute("SELECT exact FROM quantity WHERE fid=? AND n=? AND side='value'",
                                  (fid,n)).fetchone()[0])
        measured=readings[i]
        match=None if x is None else int(x==measured)
        db.execute('INSERT INTO readback VALUES (?,?,?,?,?,?,?,?)',
                   (fid,n,kind,atom,str(x) if x is not None else None,str(measured),match,digest))
    return dict(profile=profile.name,build=plan['build'],seed=plan['seed'],log=digest,
                n=len(rows),other_errors=len(errors))


def attach(db,a,b):
    db.execute("""CREATE TABLE readback(fid INTEGER,n INTEGER,kind TEXT,atom TEXT,
                exact TEXT,measured TEXT,matched INTEGER,log TEXT,PRIMARY KEY(fid,n))""")
    arms=[record(db,a,False),record(db,b,True)]
    if arms[0]['log']==arms[1]['log'] or any(arms[0][k]!=arms[1][k] for k in ('seed','build')):
        raise ValueError('unmatched runs')
    db.execute("CREATE INDEX by_atom ON readback(kind,atom)")
    db.execute("""UPDATE binding SET measured=(SELECT r.measured FROM readback r
               WHERE r.kind='definition' AND r.fid=binding.origin AND r.n=binding.definition)
               WHERE definition IS NOT NULL""")
    db.execute("""UPDATE binding SET measured=(SELECT r.measured FROM readback r
               WHERE r.kind='literal' AND r.atom=binding.atom)
               WHERE status='literal'""")
    db.execute("""
    CREATE TABLE scalar_checks AS
      SELECT q.fid,q.n,q.status,q.role,q.exact,r.measured,r.matched,r.log FROM quantity q
      JOIN node t USING(fid,n) JOIN readback r ON r.kind='literal' AND r.atom=t.v
      WHERE q.side='value' AND q.status='literal'
      UNION ALL
      SELECT q.fid,q.n,q.status,q.role,q.exact,r.measured,r.matched,r.log FROM quantity q
      JOIN readback r USING(fid,n) WHERE q.status='formula' AND q.side='value'
      UNION ALL
      SELECT q.fid,q.n,q.status,q.role,q.exact,r.measured,r.matched,r.log FROM quantity q
      JOIN dependency d USING(fid,n) JOIN readback r ON r.fid=d.source AND r.n=d.definition
      WHERE q.side='value' AND q.status='constant';
    """)
    db.execute('CREATE UNIQUE INDEX scalar_site ON scalar_checks(fid,n)')
    count=db.execute("""SELECT count(*) FROM quantity WHERE exact IS NOT NULL AND side='value'""").fetchone()[0]
    actual=db.execute('SELECT count(*) FROM scalar_checks').fetchone()[0]
    if count!=actual:
        raise ValueError('numeric coverage changed')
    return dict(arms=arms,comparison=db.execute('SELECT kind,matched,count(*) FROM readback GROUP BY kind,matched').fetchall(),
                sites=actual,context='script_value base only, not the final effect')


def export(db,out):
    with (out/'readback.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        q=db.execute("""SELECT readback.kind,atom,exact,measured,matched,path,line FROM readback
            LEFT JOIN files USING(fid) LEFT JOIN node USING(fid,n) ORDER BY readback.kind,matched,fid,n""")
        w.writerow(x[0] for x in q.description)
        w.writerows(q)
    with (out/'differences.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        q=db.execute("""SELECT path,line,k,op,v,s.exact,s.measured,ancestry FROM scalar_checks s
            JOIN files USING(fid) JOIN node USING(fid,n) JOIN context USING(fid,n)
            WHERE s.matched=0 ORDER BY path,line""")
        w.writerow(x[0] for x in q.description)
        w.writerows(q)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('db','a','b'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    with closing(sqlite3.connect(a.db.resolve().as_uri()+'?mode=rw',uri=True)) as db,db:
        db.execute('BEGIN')
        info=attach(db,a.a,a.b)
        export(db,a.db.parent)
        print(json.dumps(info,indent=2))
