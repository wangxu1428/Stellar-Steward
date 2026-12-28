"""Build an offline browser for the private catalog. Nothing is fetched at runtime."""
import argparse
import base64
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import zlib
from research.atlas40 import reconstruct


def conditions(db):
    """Link lexical gates, keeping each branch's siblings separate."""
    gates={'potential','trigger','limit','allow','possible','prerequisites','condition',
           'show_if','can_build','is_valid'}
    texts=[]
    links={}
    for fid, in db.execute('SELECT DISTINCT fid FROM quantity'):
        tree=db.execute('SELECT n,parent,line,k,op,v FROM node WHERE fid=? ORDER BY n',(fid,)).fetchall()
        owners={}
        for i,(n,parent,line,k,op,v) in enumerate(tree):
            if k not in gates or v is not None or parent<0:
                continue
            j=i+1
            while j<len(tree) and tree[j][1]>=n:
                j+=1
            part=[(m,-1 if m==n else p,l,key,sign,val) for m,p,l,key,sign,val in tree[i:j]]
            owners.setdefault(parent,[]).append(len(texts))
            texts.append([line,' '.join(reconstruct(part))])
        for n, in db.execute('SELECT n FROM context WHERE fid=?',(fid,)):
            p=tree[n][1]
            ids=[]
            while p>=0:
                ids.extend(owners.get(p,()))
                p=tree[p][1]
            if ids:
                links[fid,n]=ids
    return texts,links


def payload(db):
    texts,links=conditions(db)
    paths=dict(db.execute('SELECT fid,path FROM files'))
    labels={(f,n):[kind,key,name] for kind,key,name,f,n in db.execute(
        'SELECT kind,name,text,fid,n FROM cn_symbols WHERE n>=0')}
    rows=[]
    sql="""SELECT q.fid,q.n,q.root,q.ancestry,q.line,q.side,q.k,q.op,q.v,q.status,
        q.exact,r.measured,r.matched,top.k,q.role FROM numbers q
        LEFT JOIN scalar_checks r ON r.fid=q.fid AND r.n=q.n AND q.side='value'
        JOIN node top ON top.fid=q.fid AND top.n=q.root ORDER BY q.fid,q.n,q.side"""
    for f,n,root,scope,line,side,k,op,v,status,exact,actual,match,key,role in db.execute(sql):
        path=paths[f]
        area=path.split('/')[1] if path.startswith('common/') else path.split('/')[0]
        kind,name,text=labels.get((f,root),[area,key,None])
        if side=='key':
            k,op,v='数值键','',k
        elif not k:
            k='列表项'
        if match==0:
            status='difference'
        rows.append([area,name,text,k,op,v,exact,actual,status,f,line,' › '.join(json.loads(scope)),kind,
                     links.get((f,n))])
    components=list(db.execute("""SELECT w.fid,name,field,csv_value,ods_value,source_row,ods_row,status
        FROM weapon w ORDER BY w.fid,source_row,field"""))
    bindings=list(db.execute("""SELECT b.caller,c.line,b.fid,t.line,t.k,t.v,b.atom,b.exact,b.measured
        FROM binding b JOIN node c ON c.fid=b.caller AND c.n=b.site
        JOIN node t ON t.fid=b.fid AND t.n=b.n WHERE b.exact IS NOT NULL ORDER BY b.caller,c.line,t.line"""))
    return dict(version=db.execute("select version from run").fetchone()[0],paths=paths,rows=rows,
                bindings=bindings,weapons=components,conditions=texts)


def build(database,dest):
    with closing(sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        data=payload(db)
    raw=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
    encoded=base64.b64encode(zlib.compress(raw,6)).decode()
    page=Path(__file__).with_suffix('.html').read_text('utf8')
    if page.count('__PAYLOAD__')!=1:
        raise ValueError('missing data slot')
    with dest.open('x',encoding='utf8') as fp:
        fp.write(page.replace('__PAYLOAD__',encoded))
    print({k:len(data[k]) for k in ['rows','bindings','weapons']})


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('database',type=Path)
    parser.add_argument('dest',type=Path)
    build(**vars(parser.parse_args()))
