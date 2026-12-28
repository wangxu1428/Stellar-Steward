"""Build a private, local structural index. Never distribute the resulting database.

This is an ordered syntax tree, not an interpreter. Keep quoted tokens, duplicate
assignments, anonymous list elements, non-equality operators and source locations.
"""
import argparse
from collections import defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import time

ROOTS = ('common','events','map','prescripted_countries','unchecked_defines','dlc_metadata')
TOKEN = re.compile(r'#[^\n]*|"(?:[^"\\]|\\.)*"|@\\?\[[^\]]*\]|>=|<=|!=|==|\?=|[{}=<>]|[^\s{}="#<>!?]+|[!?"]')
OPS = {'>=','<=','!=','==','?=','=','>','<'}
LABEL = re.compile(r'^\s*([^\s:#]+):[0-9]*\s*"')
KINDS = {'scripted_effects':'effect','scripted_triggers':'trigger',
         'script_values':'value','technology':'tech','ascension_perks':'perk',
         'on_actions':'hook','situations':'situation','buildings':'building',
         'districts':'district','traits':'trait','pop_jobs':'job',
         'traditions':'tradition','edicts':'edict','static_modifiers':'static'}
TESTS = {'has_technology':'tech','can_research_technology':'tech',
         'has_ascension_perk':'perk','has_trait':'trait','has_building':'building',
         'has_district':'district','has_tradition':'tradition','has_edict':'edict'}
SCHEMA = """
CREATE TABLE files(fid INTEGER PRIMARY KEY,path TEXT UNIQUE,kind TEXT,bytes INTEGER,sha256 TEXT);
CREATE TABLE node(fid INTEGER,n INTEGER,parent INTEGER,line INTEGER,k TEXT,op TEXT,v TEXT);
CREATE TABLE symbol(kind TEXT,name TEXT,fid INTEGER,n INTEGER);
CREATE TABLE link(fid INTEGER,n INTEGER,kind TEXT,target TEXT,form TEXT,status TEXT);
CREATE TABLE expansion(fid INTEGER,n INTEGER,template INTEGER,source INTEGER,kind TEXT,name TEXT);
CREATE TABLE bound(caller INTEGER,site INTEGER,fid INTEGER,n INTEGER,kind TEXT,target TEXT,status TEXT);
CREATE TABLE label(fid INTEGER,line INTEGER,name TEXT);
CREATE TABLE component(fid INTEGER,line INTEGER,cells TEXT);
CREATE TABLE issue(fid INTEGER,reason TEXT);
CREATE TABLE run(version TEXT,manifest TEXT);
"""
# n is a per-file preorder index. A NULL v denotes a block. Root parent = -1.


def plain(s):
    return s[1:-1] if s is not None and s.startswith('"') and s.endswith('"') else s


def parse(text):
    tokens=[]
    pos=0
    line=1
    for m in TOKEN.finditer(text):
        gap=text[pos:m.start()]
        if gap.strip():
            raise ValueError(f"unhandled token at {line}")
        line+=gap.count('\n')
        tok=m[0]
        if tok=='"':
            raise ValueError(f"unclosed quote at {line}")
        if tok.startswith(('@[','@\\[')) and not tok.endswith(']'):
            raise ValueError(f"unclosed expression at {line}")
        if tok[0]!='#':
            tokens.append((tok,line))
        line+=tok.count('\n')
        pos=m.end()
    if text[pos:].strip():
        raise ValueError("unhandled trailing token")
    rows=[]
    parents=[-1]
    i=0
    while i<len(tokens):
        val,ln=tokens[i]
        i+=1
        if val=='}':
            if len(parents)==1:
                raise ValueError(f"unexpected close at {ln}")
            parents.pop()
            continue
        k=op=''
        if val!='{' and i<len(tokens) and tokens[i][0] in OPS:
            k,op=val,tokens[i][0]
            i+=1
            if i==len(tokens) or tokens[i][0]=='}':
                raise ValueError(f"missing value at {ln}")
            val=tokens[i][0]
            i+=1
        n=len(rows)
        rows.append((n,parents[-1],ln,k,op,None if val=='{' else val))
        if val=='{':
            parents.append(n)
    if len(parents)>1:
        raise ValueError(f"unclosed block at {rows[parents[-1]][2]}")
    if list(reconstruct(rows))!=[t for t,_ in tokens]:
        raise ValueError("token round trip failed")
    return rows


def reconstruct(rows):
    stack=[-1]
    for n,parent,_,k,op,v in rows:
        while stack[-1]!=parent:
            yield '}'
            stack.pop()
        if k:
            yield k
            yield op
        if v is None:
            yield '{'
            stack.append(n)
        else:
            yield v
    for _ in stack[1:]:
        yield '}'


def category(path):
    if path.startswith('common/ideologies/tenets/'):
        return 'tenet'
    if path.startswith('common/') and path.count('/')==2:
        return KINDS.get(path.split('/')[1])


def is_event(k):
    return k=='event' or k.endswith('_event')


def collect(db,fid,path,rows):
    folder=path.split('/')[1]
    inline=path.startswith('common/inline_scripts/')
    defs=[]
    links=[]
    if inline:
        defs.append(('inline',path.split('/',2)[2].removesuffix('.txt'),fid,-1))
    for n,p,_,raw,op,val in rows:
        key,v=plain(raw),plain(val)
        parent=plain(rows[p][3]) if p>=0 else ''
        if p==-1 and v is None and key and not inline and path.startswith('common/'):
            defs.append(('block',key,fid,n))
            if category(path) and key!='inline_script':
                defs.append((category(path),key,fid,n))
        if key=='id' and is_event(parent) and v:
            if path.startswith('events/') and rows[p][1]==-1:
                defs.append(('event',v,fid,p))
            elif inline and rows[p][1]==-1:
                links.append((fid,n,'event',v,'inline-call'))
            else:
                links.append((fid,n,'event',v,'call'))
        if parent in ('events','random_events') and v and v!='0' and (not key or key.isdigit()):
            links.append((fid,n,'event',v,parent))
        if key=='inline_script' or (parent=='inline_script' and key=='script'):
            if v:
                links.append((fid,n,'inline',v.removesuffix('.txt'),'inline'))
        if key in TESTS and v and v not in ('yes','no') and (key,v)!=('has_trait','any_negative'):
            links.append((fid,n,TESTS[key],v,key))
        if not key and v and parent in ('prerequisites','OR') and folder=='technology':
            if parent=='prerequisites' or (rows[p][1]>=0 and rows[rows[p][1]][3]=='prerequisites'):
                links.append((fid,n,'tech',v,'any' if parent=='OR' else 'all'))
        if v and v.startswith('value:'):
            links.append((fid,n,'value',v[6:].split('|')[0],'value'))
    db.executemany('INSERT INTO symbol VALUES (?,?,?,?)',defs)
    db.executemany('INSERT INTO link VALUES (?,?,?,?,?,NULL)',links)


def expand(db):
    """Resolve one level of explicit scalar template arguments, keeping both origins."""
    scripts=dict(db.execute("SELECT name,fid FROM symbol WHERE kind='inline'"))
    calls=list(db.execute("""SELECT f.path,a.fid,a.n,a.v FROM node a JOIN files f USING(fid)
        WHERE a.parent=-1 AND a.k='inline_script' AND f.path NOT LIKE 'common/inline_scripts/%'"""))
    templates=defaultdict(list)
    for fid,n,k in db.execute("""SELECT fid,n,k FROM node WHERE parent=-1 AND v IS NULL
            AND fid IN (SELECT fid FROM symbol WHERE kind='inline')"""):
        templates[fid].append((n,plain(k)))
    expanded=[]
    for path,fid,n,script in calls:
        kind='event' if path.startswith('events/') else category(path)
        if not kind:
            continue
        args={k:plain(v) for k,v in db.execute(
            'SELECT k,v FROM node WHERE fid=? AND parent=? AND v IS NOT NULL',(fid,n))}
        template=scripts.get((plain(script) or args.get('script','')).removesuffix('.txt'))
        for src,key in templates.get(template,()):
            if kind=='event':
                if not is_event(key):
                    continue
                row=db.execute("SELECT v FROM node WHERE fid=? AND parent=? AND k='id'",(template,src)).fetchone()
                if not row or not row[0]:
                    continue
                key=plain(row[0])
            if not key or key=='inline_script':
                continue
            value=re.sub(r'\$(\w+)\$',lambda m:args.get(m[1],m[0]),key)
            if '$' not in value:
                expanded.append((fid,n,template,src,kind,value))
    db.executemany('INSERT INTO expansion VALUES (?,?,?,?,?,?)',expanded)
    db.execute('INSERT INTO symbol SELECT kind,name,fid,n FROM expansion')
    # A top-level event block in a template is a call unless used to define an event.
    db.execute("""DELETE FROM link WHERE form='inline-call' AND (fid,n) IN (
        SELECT a.fid,a.n FROM expansion e JOIN node a ON a.fid=e.template AND a.parent=e.source
        WHERE e.kind='event' AND a.k='id')""")


def bind_arguments(db):
    """Keep the raw template link. Record concrete targets separately for each call site."""
    pending=defaultdict(list)
    for fid,n,kind,name in db.execute("SELECT fid,n,kind,target FROM link WHERE status='parameter'"):
        pending[fid].append((n,kind,name))
    calls=db.execute("""SELECT a.fid,a.n,a.k,a.parent,b.fid,b.n
        FROM link l JOIN symbol b ON b.name=l.target AND b.kind=l.kind
        JOIN node a ON a.fid=l.fid AND a.n=l.n
        WHERE l.status='unique' AND l.kind IN ('inline','effect','trigger')""")
    seen=set()
    for caller,n,key,parent,fid,root in calls:
        if fid not in pending:
            continue
        # A file can contain many scripted effects. Only bind descendants of this one.
        site=parent if key=='script' else n
        args={k:plain(v) for k,v in db.execute(
            'SELECT k,v FROM node WHERE fid=? AND parent=? AND v IS NOT NULL',(caller,site))}
        if not args:
            continue
        stop=None
        if root>=0:
            stop=db.execute('SELECT min(n) FROM node WHERE fid=? AND parent=-1 AND n>?',
                            (fid,root)).fetchone()[0]
        for source,group,target in pending[fid]:
            if source<=root or (stop is not None and source>=stop):
                continue
            value=re.sub(r'\$(\w+)\$',lambda m:args.get(m[1],m[0]),target)
            if not value or '$' in value:
                continue
            seen.add((caller,n,fid,source,group,value))
    db.executemany('INSERT INTO bound VALUES (?,?,?,?,?,?,NULL)',sorted(seen))
    db.execute("""UPDATE bound SET status=CASE coalesce((SELECT ct FROM matches
        WHERE matches.kind=bound.kind AND matches.name=bound.target),0)
        WHEN 0 THEN 'missing' WHEN 1 THEN 'unique' ELSE 'ambiguous' END""")


def finish(db):
    db.executescript("""
    CREATE INDEX byname ON symbol(kind,name);
    CREATE INDEX byfile ON node(fid,n);
    CREATE INDEX byparent ON node(fid,parent);
    CREATE INDEX bykey ON node(k);
    CREATE INDEX bylabel ON label(name);
    """)
    expand(db)
    db.executescript("""
    INSERT INTO link
        SELECT a.fid,a.n,b.kind,a.k,'named',NULL FROM node a
        JOIN (SELECT DISTINCT name,kind FROM symbol WHERE kind IN ('trigger','effect')) b
        ON a.k=b.name WHERE a.parent>=0;
    CREATE TEMP TABLE matches AS SELECT kind,name,count(*) AS ct FROM symbol GROUP BY kind,name;
    CREATE UNIQUE INDEX lookup ON matches(kind,name);
    UPDATE link SET status=CASE WHEN instr(target,'$') THEN 'parameter'
        ELSE CASE coalesce((SELECT ct FROM matches WHERE matches.kind=link.kind
                  AND matches.name=link.target),0)
            WHEN 0 THEN 'missing' WHEN 1 THEN 'unique' ELSE 'ambiguous' END END;
    CREATE INDEX targets ON link(kind,target);
    CREATE INDEX origins ON link(fid,n);
    CREATE VIEW unresolved AS SELECT path,line,kind,target,form,status
      FROM link JOIN node USING(fid,n) JOIN (SELECT fid,path FROM files) USING(fid)
      WHERE status<>'unique';
    """)
    bind_arguments(db)
    if db.execute('PRAGMA integrity_check').fetchone()!=('ok',):
        raise RuntimeError("database failed integrity check")


def sources(root):
    for name in ROOTS:
        for p in sorted((root/name).rglob('*')):
            if not p.is_file():
                continue
            kind='inventory'
            if p.suffix=='.txt' or (not p.suffix and 'inline_scripts' in p.parts):
                kind='script'
            elif p.suffix=='.csv':
                kind='csv'
            yield p,kind
    for p in sorted((root/'localisation').rglob('*.yml')):
        yield p,'label'


def build(root,output):
    start=time.monotonic()
    version=json.loads((root/'launcher-settings.json').read_text('utf-8-sig'))['version']
    if not (root/'common/technology').is_dir() or not (root/'events').is_dir():
        raise ValueError('missing base game')
    with output.open('xb'):
        pass
    db=sqlite3.connect(output)
    manifest=hashlib.sha256()
    try:
        db.executescript(SCHEMA)
        for fid,(p,kind) in enumerate(sources(root)):
            path=p.relative_to(root).as_posix()
            raw=p.read_bytes()
            digest=hashlib.sha256(raw).hexdigest()
            manifest.update((path+'\0'+digest+'\n').encode())
            db.execute('INSERT INTO files VALUES (?,?,?,?,?)',(fid,path,kind,len(raw),digest))
            if kind=='inventory':
                continue
            try:
                s=raw.decode('utf-8-sig')
                if kind=='script':
                    rows=parse(s)
                    db.executemany('INSERT INTO node VALUES (?,?,?,?,?,?,?)',((fid,*r) for r in rows))
                    collect(db,fid,path,rows)
                elif kind=='csv':
                    reader=csv.reader(io.StringIO(s),delimiter=';',strict=True)
                    db.executemany('INSERT INTO component VALUES (?,?,?)',
                        ((fid,reader.line_num,json.dumps(r)) for r in reader))
                elif kind=='label':
                    db.executemany('INSERT INTO label VALUES (?,?,?)',
                        ((fid,i,m[1]) for i,line in enumerate(s.splitlines(),1) if (m:=LABEL.match(line))))
            except (ValueError,csv.Error) as e:
                db.execute('INSERT INTO issue VALUES (?,?)',(fid,str(e)))
        finish(db)
        db.execute('INSERT INTO run VALUES (?,?)',(version,manifest.hexdigest()))
        db.commit()
        return dict(version=version,manifest=manifest.hexdigest(),seconds=round(time.monotonic()-start,3),
                    counts={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0]
                            for t in ('files','node','label','component','symbol','link','expansion','bound','issue')},
                    files=db.execute('SELECT kind,count(*) FROM files GROUP BY kind').fetchall(),
                    links=db.execute('SELECT kind,status,count(*) FROM link GROUP BY kind,status').fetchall(),
                    issues=db.execute('SELECT path,reason FROM issue JOIN files USING(fid)').fetchall())
    finally:
        db.close()


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('root',type=Path)
    cli.add_argument('output',type=Path)
    a=cli.parse_args()
    stats=build(a.root,a.output)
    print(json.dumps(stats,indent=2))
    if stats['issues']:
        raise SystemExit(2)
