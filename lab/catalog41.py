"""Assemble a new verified local catalog from installation + two isolated native readbacks."""
import argparse
from contextlib import closing
import csv
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from research import atlas40, numbers41, sheets41, threshold41
from . import readback41


def dictionary(db,game):
    db.execute('CREATE TABLE chinese(fid INTEGER,line INTEGER,name TEXT,text TEXT)')
    for fid,path,digest in db.execute("""SELECT fid,path,sha256 FROM files
        WHERE kind='label' AND path LIKE 'localisation/simp_chinese/%'"""):
        raw=(game/path).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=digest:
            raise ValueError('Changed label file')
        lines=raw.decode('utf-8-sig').splitlines()
        rows=[]
        for i,name in db.execute("SELECT line,name FROM label WHERE fid=?",(fid,)):
            line=lines[i-1]
            m=atlas40.LABEL.match(line)
            if not m or m[1]!=name:
                raise ValueError('Changed label key')
            body=line[m.end():]
            value=re.match(r'(?:[^"\\]|\\.)*',body)[0]
            rows.append((fid,i,name,value))
        db.executemany('INSERT INTO chinese VALUES (?,?,?,?)',rows)
    db.execute('CREATE INDEX cn_name ON chinese(name)')
    db.execute('CREATE INDEX symbol_name ON symbol(name,kind)')
    db.execute('CREATE INDEX symbol_root ON symbol(fid,n)')
    db.execute('CREATE TABLE cn_symbols(kind TEXT,name TEXT,text TEXT,fid INTEGER,n INTEGER)')
    labels=dict(db.execute("""SELECT name,min(text) FROM chinese GROUP BY name
                              HAVING count(distinct text)=1"""))
    def resolve(key):
        seen=set()
        while key in labels and key not in seen:
            seen.add(key)
            text=labels[key]
            match=re.fullmatch(r'\$([^|$]+)\$',text)
            if not match or match[1] not in labels:
                return text
            key=match[1]
        return None
    for kind,name,fid,n in db.execute("SELECT kind,name,fid,n FROM symbol WHERE kind!='block'"):
        key={'job':'job_', 'edict':'edict_'}.get(kind,'')+name
        if kind=='event':
            titles=db.execute("""SELECT DISTINCT v FROM node WHERE fid=? AND parent=?
                AND k='title' AND v IS NOT NULL""",(fid,n)).fetchall()
            if len(titles)==1:
                key=atlas40.plain(titles[0][0])
        db.execute("INSERT INTO cn_symbols VALUES (?,?,?,?,?)",(kind,name,resolve(key),fid,n))
    db.execute('CREATE INDEX lookup_name ON cn_symbols(name,kind)')
    db.execute('CREATE INDEX lookup_text ON cn_symbols(text)')
    db.execute('CREATE INDEX lookup_root ON cn_symbols(fid,n)')
    db.execute("""CREATE VIEW cn_numbers AS
        SELECT s.kind,s.name,s.text,q.path,q.line,q.ancestry,q.k,q.op,q.v,q.status,q.exact,r.measured
        FROM cn_symbols s JOIN numbers q ON q.fid=s.fid AND q.root=s.n
        LEFT JOIN scalar_checks r ON r.fid=q.fid AND r.n=q.n
        WHERE q.side='value'""")
    return db.execute('SELECT count(*) FROM chinese').fetchone()[0]


def csv_export(db,out):
    for name,sql in [
        ('conflicts',"""SELECT path,source_row,ods_row,name,field,csv_value,ods_value,status
            FROM weapon JOIN files USING(fid) WHERE status NOT IN ('equal','both_blank')
            ORDER BY path,source_row,field"""),
        ('calls',"""SELECT f.path,t.line,p.path,a.line,a.k,a.v,b.atom,b.exact,b.measured,b.status
            FROM binding b JOIN files f ON b.caller=f.fid JOIN files p ON b.fid=p.fid
            JOIN node t ON t.fid=b.caller AND t.n=b.site JOIN node a ON a.fid=b.fid AND a.n=b.n
            WHERE b.status!='other' ORDER BY f.path,t.line,a.line"""),
        ('definitions',"""SELECT s.kind,s.name,s.text,f.path,n.line FROM cn_symbols s
            JOIN files f ON f.fid=s.fid LEFT JOIN node n ON n.fid=s.fid AND n.n=s.n
            ORDER BY s.kind,s.name""")]:
        with (out/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f)
            cursor=db.execute(sql)
            w.writerow([x[0] for x in cursor.description] if name!='calls' else
                       ['调用文件','行','模板','模板行','字段','参数','展开值','精确分数','标量实测','状态'])
            for row in cursor:
                w.writerow([("'"+v if isinstance(v,str) and v.startswith(('=','+','@')) else v)
                            for v in row])


def build(game,out,a,b):
    out.mkdir(exist_ok=False)
    dest=out/'catalog.sqlite'
    base=atlas40.build(game,dest)
    if base['issues']:
        raise ValueError(base['issues'][:3])
    with closing(sqlite3.connect(dest)) as db,db:
        db.execute('BEGIN')
        numbers41.index(db)
        sheets41.collect(db,game)
        measurements=readback41.attach(db,a,b)
        labels=dictionary(db,game)
        checks=threshold41.histogram(db)
        report=dict(atlas=base,values=numbers41.report(db,out),tables=sheets41.report(db,out),
                    native=measurements,chinese=labels,
                    comparison_sites=sum(x[-1] for x in checks),
                    histogram_sha=hashlib.sha256(json.dumps(checks).encode()).hexdigest())
        readback41.export(db,out)
        csv_export(db,out)
        db.execute('ANALYZE')
        if db.execute("PRAGMA integrity_check").fetchone()!=('ok',):
            raise ValueError('SQLite integrity failure')
    (out/'summary.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('game','out','a','b'):
        p.add_argument(name,type=Path)
    args=p.parse_args()
    report=build(**vars(args))
    print(report['values'],report['native']['comparison'])
