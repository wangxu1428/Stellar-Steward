"""Attach reversible numeric facts to a *new* local atlas. No execution of game text."""
import argparse
import ast
from collections import defaultdict
from contextlib import closing
from fractions import Fraction
import csv
import json
from pathlib import Path
from .atlas40 import plain
import re
import sqlite3

NUMBER=re.compile(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?')
NAME=re.compile(r'@[A-Za-z_0-9]+')
SCHEMA="""
CREATE TABLE constant(fid INTEGER,n INTEGER,name TEXT,scope TEXT,raw TEXT,PRIMARY KEY(fid,n));
CREATE TABLE quantity(fid INTEGER,n INTEGER,side TEXT,role TEXT,status TEXT,exact TEXT,amount REAL,
                      PRIMARY KEY(fid,n,side));
CREATE TABLE dependency(fid INTEGER,n INTEGER,name TEXT,source INTEGER,definition INTEGER,scope TEXT);
CREATE TABLE context(fid INTEGER,n INTEGER,root INTEGER,ancestry TEXT,PRIMARY KEY(fid,n));
CREATE TABLE binding(caller INTEGER,site INTEGER,fid INTEGER,n INTEGER,atom TEXT,exact TEXT,
    measured TEXT,origin INTEGER,definition INTEGER,status TEXT,PRIMARY KEY(caller,site,fid,n));
CREATE VIEW numbers AS SELECT path,line,fid,n,root,ancestry,k,op,v,side,role,status,exact,amount
  FROM quantity JOIN node USING(fid,n) JOIN files USING(fid) JOIN context USING(fid,n);
CREATE VIEW overrides AS SELECT f.path,a.name,a.raw AS local_value,b.raw AS global_value
  FROM constant a JOIN constant b ON a.name=b.name JOIN files f ON a.fid=f.fid
  WHERE a.scope='file' AND b.scope='global' AND a.raw!=b.raw;
"""


def arithmetic(raw,lookup):
    """Only literals, variable names, parentheses and four rational operations."""
    text=raw[raw.index('[')+1:-1].strip()
    if not re.fullmatch(r'[A-Za-z_0-9.+*/() \t\r\n-]+',text):
        raise ValueError('unsupported syntax')
    def visit(x):
        if isinstance(x,ast.Name):
            return lookup('@'+x.id)
        if isinstance(x,ast.Constant):
            atom=ast.get_source_segment(text,x)
            if NUMBER.fullmatch(atom):
                return Fraction(atom)
        if isinstance(x,ast.UnaryOp):
            if isinstance(x.op,ast.USub):
                return -visit(x.operand)
            if isinstance(x.op,ast.UAdd):
                return visit(x.operand)
        if isinstance(x,ast.BinOp):
            a,b=visit(x.left),visit(x.right)
            if isinstance(x.op,ast.Add):return a+b
            if isinstance(x.op,ast.Sub):return a-b
            if isinstance(x.op,ast.Mult):return a*b
            if isinstance(x.op,ast.Div):return a/b
        raise ValueError('unsupported expression')
    return visit(ast.parse(text,mode='eval').body)


def declarations(db):
    found=defaultdict(dict)
    for fid,n,k,v,path in db.execute("""SELECT fid,n,k,v,path FROM node JOIN files USING(fid)
                                     WHERE parent=-1 AND k LIKE '@%' ORDER BY fid,n"""):
        global_scope=path.startswith('common/scripted_variables/')
        scope=-1 if global_scope else fid
        if k in found[scope]:
            raise ValueError('duplicate constant in one scope: '+k)
        if not NAME.fullmatch(k) or not v or not NUMBER.fullmatch(v):
            raise ValueError('nonliteral declaration: '+k)
        found[scope][k]=(fid,n,Fraction(v))
        db.execute("INSERT INTO constant VALUES (?,?,?,?,?)",
                   (fid,n,k,'global' if global_scope else 'file',v))
    return found


def classify(atom,lookup):
    if atom.startswith('"'):
        return ('quoted',None) if NUMBER.fullmatch(atom[1:-1]) else (None,None)
    if NUMBER.fullmatch(atom):
        return 'literal',Fraction(atom)
    if atom.startswith(('value:','trigger:','modifier:')):
        return 'runtime',None
    if '$' in atom:
        return 'parameter',None
    if atom.startswith('@\\['):
        return 'deferred',None
    try:
        if NAME.fullmatch(atom):
            return 'constant',lookup(atom)
        if atom.startswith('@['):
            return 'formula',arithmetic(atom,lookup)
    except KeyError:
        return 'unresolved',None
    except (ArithmeticError,SyntaxError,ValueError):
        return 'unsupported',None
    return ('unsupported',None) if atom.startswith('@') else (None,None)


PARAM=re.compile(r'\$(\w+)(?:\|([^$]*))?\$')


def substitute(value,args):
    def replacement(m):
        if m[1] in args:
            return args[m[1]]
        return m[2] if m[2] is not None else m[0]
    return PARAM.sub(replacement,value)


def bindings(db,symbols):
    """One explicit inline call only. Keep unresolved and non-numeric substitutions separate."""
    targets=defaultdict(list)
    for fid,n,v in db.execute("""SELECT fid,n,v FROM quantity JOIN node USING(fid,n)
        JOIN files USING(fid) WHERE path LIKE 'common/inline_scripts/%'
        AND status IN ('unresolved','parameter') AND side='value'"""):
        targets[fid].append((n,v))
    for caller,site,key,parent,fid in db.execute("""SELECT l.fid,l.n,t.k,t.parent,s.fid
        FROM link l JOIN node t USING(fid,n) JOIN symbol s ON s.kind=l.kind AND s.name=l.target
        WHERE l.kind='inline' AND l.status='unique'"""):
        if fid not in targets:
            continue
        args={}
        if key=='script':
            for k,v in db.execute('SELECT k,v FROM node WHERE fid=? AND parent=?',(caller,parent)):
                k=plain(k)
                if k and k!='script':
                    args[k]=plain(v) if v is not None and k not in args else '$DYNAMIC$'
        for n,v in targets[fid]:
            value=substitute(v,args)
            origin=definition=number=None
            if '$' in value:
                status='parameter'
            elif NAME.fullmatch(value):
                defs=[symbols[i][value] for i in {fid,caller} if value in symbols[i]]
                if len(defs)>1:
                    status='ambiguous'
                elif defs or value in symbols[-1]:
                    origin,definition,number=defs[0] if defs else symbols[-1][value]
                    status='local' if defs else 'global'
                else:
                    status='missing'
            elif NUMBER.fullmatch(value):
                status='literal'
                number=Fraction(value)
            else:
                status='other'
            db.execute("INSERT INTO binding VALUES (?,?,?,?,?,?,?,?,?,?)",
                (caller,site,fid,n,value,str(number) if number is not None else None,
                 None,origin,definition,status))


def index(db):
    if db.execute('SELECT count(*) FROM issue').fetchone()[0]:
        raise ValueError('incomplete script parse')
    for command in SCHEMA.split(';'):
        if command.strip():
            db.execute(command)
    symbols=declarations(db)
    for fid, in db.execute("SELECT fid FROM files WHERE kind='script' ORDER BY fid"):
        parents={-1:(-1,())}
        facts=[]
        deps=[]
        contexts=[]
        for n,parent,k,op,v in db.execute('SELECT n,parent,k,op,v FROM node WHERE fid=? ORDER BY n',(fid,)):
            root,chain=parents[parent]
            if parent==-1:
                root=n
            if v is None:
                parents[n]=(root,chain+(k or '[]',))
            def lookup(key):
                record=symbols[fid].get(key) or symbols[-1].get(key)
                if not record:
                    deps.append((fid,n,key,None,None,'missing'))
                    raise KeyError(key)
                origin,pos,num=record
                deps.append((fid,n,key,origin,pos,'file' if key in symbols[fid] else 'global'))
                return num
            recorded=False
            for side,atom in (('key',k),('value',v)):
                if not atom:
                    continue
                if side=='key':
                    if not NUMBER.fullmatch(atom):
                        continue
                    role='numeric_key'
                elif k.startswith('@') and parent==-1:
                    role='definition'
                elif not k:
                    role='item'
                elif op!='=':
                    role='comparison'
                else:
                    role='assignment'
                status,x=classify(atom,lookup)
                if status is None:
                    continue
                recorded=True
                facts.append((fid,n,side,role,status,str(x) if x is not None else None,
                              float(x) if x is not None else None))
            if recorded:
                contexts.append((fid,n,root,json.dumps(chain,separators=(',',':'),ensure_ascii=False)))
        db.executemany('INSERT INTO context VALUES (?,?,?,?)',contexts)
        db.executemany('INSERT INTO quantity VALUES (?,?,?,?,?,?,?)',facts)
        db.executemany('INSERT INTO dependency VALUES (?,?,?,?,?,?)',deps)
    bindings(db,symbols)
    for command in """
    CREATE INDEX constant_name ON constant(name);
    CREATE INDEX refs_by_origin ON dependency(source,definition);
    CREATE INDEX refs_by_site ON dependency(fid,n);
    CREATE INDEX quantity_status ON quantity(status);
    CREATE INDEX context_root ON context(fid,root);
    """.split(';'):
        if command.strip():
            db.execute(command)


def report(db,out):
    counts=dict(db.execute('SELECT status,count(*) FROM quantity GROUP BY status'))
    coverage=dict(db.execute('SELECT role,count(*) FROM quantity WHERE exact IS NOT NULL GROUP BY role'))
    for filename,query in [
        ('overrides','SELECT * FROM overrides ORDER BY path,name'),
        ('pending','''SELECT path,line,k,op,v,status,ancestry FROM numbers
                      WHERE status IN ('unsupported','unresolved','deferred') OR
                      (status='parameter' AND v LIKE '@%') ORDER BY path,line'''),
        ('categories','''SELECT substr(path,1,instr(path,'/')-1) AS section,
                         CASE WHEN path LIKE 'common/%' THEN substr(path,8,instr(substr(path,8),'/')-1) END AS category,
                         count(*) AS tracked,sum(exact IS NOT NULL) AS numeric,
                         sum(status='constant') AS constant_refs,sum(status='formula') AS formulas,
                         sum(status='runtime') AS runtime,sum(status='parameter') AS parameters
                         FROM numbers GROUP BY 1,2 ORDER BY 1,2''')]:
        with (out/(filename+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.writer(f)
            cursor=db.execute(query)
            writer.writerow(c[0] for c in cursor.description)
            writer.writerows(cursor)
    return dict(status=counts,numeric_by_role=coverage,
                binding=dict(db.execute('SELECT status,count(*) FROM binding GROUP BY status')),
                declarations=dict(db.execute("SELECT scope,count(*) FROM constant GROUP BY scope")),
                overrides=db.execute('SELECT count(*) FROM overrides').fetchone()[0])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('database',type=Path)
    a=p.parse_args()
    with closing(sqlite3.connect(a.database.resolve().as_uri()+'?mode=rw',uri=True)) as db,db:
        db.execute('BEGIN')
        index(db)
        print(json.dumps(report(db,a.database.parent),indent=2))
