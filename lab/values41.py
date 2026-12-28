"""Disposable script-value probe. Never load a user's campaign or modify game files."""
from collections import defaultdict
from contextlib import closing
from decimal import Decimal
import argparse
import json
from pathlib import Path
import re
import sqlite3

from . import program,runner
from .deficit29 import event,launch

DECIMAL=r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)'
CONTROL=(
    '@[ 1 / 3 ]','@[ 2 / 3 ]','@[ -2 / 3 ]','@[ ( 2 / 3 ) * 3 ]',
    '@[ ( -2 / 3 ) * 3 ]','@[ ( 2 * 3 ) / 3 ]','@[ ( 2 / 3 ) * 100000 ]',
    '@[ ( -2 / 3 ) * 100000 ]','@[ ( 1 / 6 ) * 100000 ]',
    '@[ ( 333 + 334 * 2 / 3 ) * 1000 ]','@[ 1.000009 * 100000 ]',
    '@[ -1.000009 * 100000 ]','@[ ( 0.33333 * 0.33333 ) * 100000 ]')


def compile_values(db,literals=False):
    groups=defaultdict(list)
    rows=[]
    for fid,n,k,v,path in db.execute("""SELECT fid,n,k,v,path FROM node JOIN files USING(fid)
        WHERE substr(k,1,1)='@' AND parent=-1 ORDER BY fid,n"""):
        if not re.fullmatch(r'@[A-Za-z0-9_]+',k) or not re.fullmatch(DECIMAL,v):
            raise ValueError("Unexpected declaration")
        group=-1 if path.startswith('common/scripted_variables/') else fid
        groups[group].append(f'{k} = {v}' if group!=-1 else '')
        rows.append([fid,n,group,k,'definition'])
    for fid,n,v in db.execute("""SELECT fid,n,v FROM node WHERE substr(v,1,2)='@[' ORDER BY fid,n"""):
        if not re.fullmatch(r'@\[[a-zA-Z0-9_ +*/().-]+\]',v):
            raise ValueError('Unsupported formula')
        rows.append([fid,n,fid,v,'formula'])
    if literals:
        groups.clear()
        rows=[]
        for i,(v,) in enumerate(db.execute("""SELECT DISTINCT v FROM node JOIN quantity USING(fid,n)
            WHERE side='value' AND status='literal' ORDER BY v""")):
            if not re.fullmatch(DECIMAL,v):
                raise ValueError('Unsupported decimal')
            rows.append([-2,i,-2,v,'literal'])
        for i,v in enumerate(CONTROL):
            rows.append([-3,i,-3,v,'control'])
    loc=[]
    effects=[]
    for i,(_,_,group,x,_) in enumerate(rows):
        groups[group].append(f'ssnum_{i} = {{ base = {x} }}')
        loc.append(f'defined_text = {{ name = GetSsn{i} value = value:ssnum_{i} }}')
    for i in range(0,len(rows),6):
        body='|'.join('[This.GetSsn'+str(j)+']' for j in range(i,min(i+6,len(rows))))
        effects.append(f'log = "SS41|{i}|{body}"')
    files={'common/script_values/ssnum_'+str(i)+'.txt':'\n'.join(body)
           for i,body in enumerate(groups.values())}
    files['common/scripted_loc/ssnum.txt']='\n'.join(loc)
    files['events/ssprobe.txt']='namespace = ssprobe\n'+event(1,'\n'.join(effects))
    return files,rows


def read(profile):
    plan=json.loads((profile/'values41.json').read_bytes())
    log=profile/'logs/game.log'
    result={}
    for s in log.read_text('utf8',errors='replace').splitlines():
        if 'SS41|' not in s:
            continue
        pos,*cells=s.split('SS41|',1)[1].split('|')
        for j,x in enumerate(cells,int(pos)):
            if j in result or not re.fullmatch(DECIMAL,x):
                raise ValueError(f'Invalid or repeated value {j}: {x[:50]}')
            result[j]=Decimal(x)
    if set(result)!=set(range(len(plan['rows']))):
        raise ValueError(f"Missing outputs: received {len(result)} of {len(plan['rows'])}")
    return plan,result,runner.digest(log)


def run(node,key,tag,db_path,literals=False):
    if not re.fullmatch(r'num41[a-z0-9]{1,18}',tag) or not re.fullmatch('[a-f0-9]{64}',key):
        raise ValueError('Bad lab ID or seed')
    node,game,exe,build=runner.installed(node.resolve())
    with closing(sqlite3.connect(db_path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        version,manifest=db.execute('SELECT * FROM run').fetchone()
        if json.loads((game/'launcher-settings.json').read_text('utf-8-sig'))['version']!=version:
            raise ValueError('Wrong game version')
        for path,digest in db.execute("SELECT path,sha256 FROM files WHERE kind='script'"):
            if not re.fullmatch(r'[\w /.$-]+',path) or '..' in path.split('/') or path.startswith('/'):
                raise ValueError('Unexpected path')
            if runner.digest(game/path)!=digest:
                raise ValueError('Changed source '+path)
        files,rows=compile_values(db,literals)
    with runner._exclusive(node):
        runner._ensure_idle()
        seed=runner.local(node/'seeds'/(key+'.sav'))
        profile=node/'profiles'/tag
        if profile.exists() or runner.digest(seed)!=key:
            raise ValueError('Need fresh lab profile and pinned seed')
        params=dict(baseline=key,months=3,replicate=0,controller='passive',random='saved')
        plan=program.prepare(profile,seed,tag,'steady',params,game=game)
        for name,text in files.items():
            f=profile/'mod/stellar_steward_observer'/name
            f.parent.mkdir(parents=True,exist_ok=True)
            with f.open('x',encoding='utf8') as handle:
                handle.write(text+'\n')
        cmds=profile/'commands_at_date.txt'
        lines=cmds.read_text('utf8').splitlines()+[f'{program.date(6)} = "event ssprobe.1"']
        cmds.write_text('\n'.join(sorted(lines,key=lambda x:x[:10]))+'\n','utf8')
        runner.write(profile/'values41.json',dict(seed=key,build=build,manifest=manifest,rows=rows))
        launch(node,game,exe,build,profile,plan,'constants',key,seed)
        _,values,digest=read(profile)
        print(len(values),digest)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('node',type=Path)
    p.add_argument('key')
    p.add_argument('tag')
    p.add_argument('db_path',type=Path)
    p.add_argument('--literals',action='store_true')
    run(**vars(p.parse_args()))
