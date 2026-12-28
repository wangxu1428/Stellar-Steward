"""Cross-check shipped component CSV against stored ODS cells without executing formulas."""
import argparse
from contextlib import closing
import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
from xml.etree import ElementTree as ET
import zipfile

T='{urn:oasis:names:tc:opendocument:xmlns:table:1.0}'
O='{urn:oasis:names:tc:opendocument:xmlns:office:1.0}'


def ods_rows(path,width):
    with zipfile.ZipFile(path) as z:
        sheets=ET.fromstring(z.read('content.xml')).findall('.//'+T+'table')
    if len(sheets)!=1:
        raise ValueError('Expected one component sheet')
    line=1
    for row in sheets[0].iter(T+'table-row'):
        repeat=int(row.get(T+'number-rows-repeated','1'))
        cells=[]
        for x in row:
            if x.tag not in (T+'table-cell',T+'covered-table-cell'):
                continue
            text=''.join(x.itertext())
            raw=x.get(O+'value',text)
            count=min(width-len(cells),int(x.get(T+'number-columns-repeated','1')))
            cells.extend([(raw,text,int(T+'formula' in x.attrib))]*count)
            if len(cells)==width:
                break
        if cells and cells[0][0] and not cells[0][0].startswith('#'):
            if repeat!=1:
                raise ValueError('Repeated nonempty key')
            yield line,cells+[('','',0)]*(width-len(cells))
        line+=repeat


def classify(a,b,visible):
    if a is None or b is None:
        return 'missing_row'
    if not a or not b:
        return 'both_blank' if a==b else 'blank_difference'
    if Decimal(a)==Decimal(b):
        return 'equal'
    if visible and Decimal(a)==Decimal(visible):
        return 'display_only'
    return 'changed'


def unique(pairs):
    result={}
    for line,row in pairs:
        key=row[0][0]
        if key in result:
            raise ValueError('Duplicate component: '+key)
        result[key]=(line,row)
    return result


def collect(db,game):
    db.execute("""CREATE TABLE weapon(fid INTEGER,source_row INTEGER,ods_row INTEGER,
        name TEXT,field TEXT,csv_value TEXT,ods_value TEXT,display TEXT,formula INTEGER,
        status TEXT,PRIMARY KEY(fid,name,field))""")
    for fid,path,digest in db.execute("SELECT fid,path,sha256 FROM files WHERE kind='csv'"):
        ods=Path(path).with_suffix('.ods')
        ref=db.execute('SELECT sha256 FROM files WHERE path=?',(ods.as_posix(),)).fetchone()
        if (not ref or hashlib.sha256((game/ods).read_bytes()).hexdigest()!=ref[0] or
                hashlib.sha256((game/path).read_bytes()).hexdigest()!=digest):
            raise ValueError('Stale component data')
        data=[(i,json.loads(raw)) for i,raw in db.execute(
            'SELECT line,cells FROM component WHERE fid=? ORDER BY line',(fid,))]
        data=[(i,x) for i,x in data if x and x[0] and not x[0].startswith('#')]
        header=data.pop(0)[1]
        if header[0]!='key' or header[-1]!='end' or any(len(row)!=len(header) for _,row in data):
            raise ValueError('Unexpected component schema')
        a=unique((i,[(s,s,0) for s in row]) for i,row in data)
        rows=list(ods_rows(game/ods,len(header)))
        if [x[0] for x in rows.pop(0)[1]]!=header:
            raise ValueError('Column mismatch')
        b=unique(rows)
        for k in sorted(a.keys()|b.keys()):
            line,x=a.get(k,(None,None))
            other,y=b.get(k,(None,None))
            for j,key in enumerate(header[1:-1],1):
                raw=x[j][0] if x else None
                val,text,expr=y[j] if y else (None,None,None)
                status=classify(raw,val,text)
                db.execute('INSERT INTO weapon VALUES (?,?,?,?,?,?,?,?,?,?)',
                           (fid,line,other,k,key,raw,val,text,expr,status))
    path,digest=db.execute("SELECT path,sha256 FROM files WHERE path LIKE '%/msgrdk_achievements.json'").fetchone()
    src=(game/path).read_bytes()
    if hashlib.sha256(src).hexdigest()!=digest:
        raise ValueError('Stale achievement mapping')
    db.execute('CREATE TABLE achievement(pdx_id TEXT PRIMARY KEY,xbla_id TEXT)')
    db.executemany('INSERT INTO achievement VALUES (?,?)',
                   [(r['pdx_id'],r['xbla_id']) for r in json.loads(src.decode('utf-8-sig'))['mapping']])


def report(db,out):
    with (out/'weapons.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        q=db.execute("""SELECT path,source_row,ods_row,name,field,csv_value,ods_value,display,
                    formula,status FROM weapon JOIN files USING(fid) ORDER BY path,source_row,field""")
        w.writerow(x[0] for x in q.description)
        w.writerows(q)
    return dict(weapons=list(db.execute("""SELECT path,count(distinct name),sum(formula)
            FROM weapon JOIN files USING(fid) GROUP BY path""")),
            checks=dict(db.execute('SELECT status,count(*) FROM weapon GROUP BY status')),
            achievements=db.execute('SELECT count(*) FROM achievement').fetchone()[0])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('database',type=Path)
    cli.add_argument('game',type=Path)
    a=cli.parse_args()
    with closing(sqlite3.connect(a.database.resolve().as_uri()+'?mode=rw',uri=True)) as db,db:
        db.execute('BEGIN')
        collect(db,a.game)
        print(json.dumps(report(db,a.database.parent),indent=2))
