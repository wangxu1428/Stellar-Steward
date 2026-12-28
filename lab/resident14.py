"""A 24 h local supervisor for real numerical work on one named Colab L4.

The clock starts once. A local restart resumes the same window. Each worker
has its own time limit and stops without further requests. No login service.
"""
import argparse
import base64
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import sys
import threading
import time
import uuid
import zlib
from . import gpu14 as gpu
from research import sweep14 as sweep

COUNT=65536
FIRST=1000
REMOTE=r"""
import fcntl, sys, time, json, traceback
from pathlib import Path
import sweep14 as s
root=Path(__file__).resolve().parent
index,limit,count=map(int,sys.argv[1:4])
digest=sys.argv[4]
until=time.monotonic()+limit
lock=open('lock','w')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
if s.revision(s.sources(root))!=digest:
    raise ValueError('source mismatch')
while time.monotonic()<until-20 and not Path('stop').exists() and index<1000000:
    p=Path(str(index)+'.json')
    if not p.exists():
        try:
            d=s.exercise(index,count)
            d.pop('assumptions',None)
            d['revision']=digest
            tmp=p.with_suffix('.tmp')
            tmp.write_text(json.dumps(d,allow_nan=False))
            tmp.replace(p)
        except BaseException as e:
            Path('failure').write_text(json.dumps([index,type(e).__name__,str(e)[:130]]))
            raise
    index+=1
"""
CONTROL=r"""
import os,sys,subprocess,json,zlib,base64
from pathlib import Path
folder=Path('/content/sst_live_'+uid)
if pack and not folder.exists():
    folder.mkdir()
    for name,src in json.loads(zlib.decompress(base64.b64decode(pack))).items():
        (folder/name).write_bytes(src.encode())
if folder.exists():
    if stop:(folder/'stop').touch()
    def running():
        try:
            p=Path('/proc')/(folder/'pid').read_text()
            return (p/'cwd').resolve(strict=True)==folder.resolve() and b'service.py' in (p/'cmdline').read_bytes()
        except OSError:return False
    if pack and not running() and not (folder/'failure').exists() and not (folder/'stop').exists() and left>30:
        with (folder/'err').open('ab') as f:
            p=subprocess.Popen([sys.executable,'-B','service.py',str(cursor),str(left),str(count),digest],
                cwd=folder,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
        (folder/'pid').write_text(str(p.pid))
    rows=[]
    for i in range(cursor,cursor+64):
        p=folder/(str(i)+'.json')
        if not p.exists(): break
        rows.append(json.loads(p.read_text()))
    fail=folder/'failure'
    print(json.dumps(dict(active=running(),rows=rows,failure=json.loads(fail.read_text()) if fail.exists() else None)))
else:
    print(json.dumps(dict(active=False,rows=[],failure=None)))
"""


def iso(t):
    return dt.datetime.fromtimestamp(t,dt.timezone.utc).astimezone().isoformat(timespec='seconds')


def command(uid,files,digest,cursor,left,start,stop):
    if start and not stop:
        content={k:v.decode('utf8') for k,v in files.items()}
        content['service.py']=REMOTE
        pack=base64.b64encode(zlib.compress(json.dumps(content).encode(),9)).decode()
    else:
        pack=''
    code=(f'uid={uid!r}\npack={pack!r}\ndigest={digest!r}\ncount={COUNT}\n'
          f'cursor={cursor}\nleft={int(left)}\nstop={bool(stop)}\n'+CONTROL)
    if len(code)>30500:
        raise ValueError('transport oversize')
    return code


def record(db,rows,digest,cursor):
    if not isinstance(rows,list) or len(rows)>64:
        raise ValueError('malformed batch')
    with db:
        for row in rows:
            sweep.validate(row,cursor,COUNT)
            if row.get('revision')!=digest:
                raise ValueError('wrong revision')
            db.execute('INSERT INTO results VALUES (?,?,?)',
                       (cursor,row['compared_fields'],json.dumps(row,allow_nan=False)))
            cursor+=1
    return cursor


def monitor(pool,ticket,folder,status,replacement):
    files=sweep.sources(gpu.ROOT)
    digest=sweep.revision(files)
    path=folder/'window.json'
    now=time.time()
    if not path.exists():
        gpu.save(path,dict(start=now,deadline=now+86400,uid=uuid.uuid4().hex[:16],
                           revision=digest,replace=replacement))
    config=json.loads(path.read_bytes())
    if config['revision']!=digest or config['deadline']-config['start']!=86400:
        raise ValueError('window mismatch')
    until=config['deadline']
    status.update(start=iso(config['start']),deadline=iso(until),revision=digest)
    db=sqlite3.connect(folder/'checks.sqlite')
    db.execute('CREATE TABLE IF NOT EXISTS results(idx INTEGER PRIMARY KEY, fields INTEGER, payload TEXT)')
    n,maximum,fields=db.execute('SELECT COUNT(*),MAX(idx),SUM(fields) FROM results').fetchone()
    cursor=FIRST+n
    if n and maximum!=cursor-1: raise ValueError('checkpoint gap')
    status.update(batches=n,cases=n*COUNT,compared_fields=fields or 0)
    retry_ticket=folder/'replacement.json'
    absent=0
    reports=0
    launch=True
    device=None
    last=time.monotonic()
    while time.time()<until:
        stop=(folder/'STOP').exists()
        status['poll']=iso(time.time())
        delay=70
        try:
            active=retry_ticket if retry_ticket.exists() else ticket
            name='runtimes/'+json.loads(active.read_bytes())['runtimeId']
            rows=pool.query()
            matches=[r for r in rows if r.get('name')==name and r.get('runtimeSpec')==gpu.SPEC]
            if not matches:
                status.update(state='waiting_for_device')
                if stop: break
                device=None
                absent=absent+1 if not rows else 0
                if absent>=3 and not retry_ticket.exists() and config['replace'] and until-time.time()>300:
                    gpu.allocate(pool,retry_ticket)
                    status.update(state='one_replacement_requested')
                    absent=0
                delay=90
            else:
                absent=0
                if device is None:
                    device=gpu.Device(pool,active)
                    launch=True
                status.update(device=device.identity[:10],replacement=active==retry_ticket)
                left=max(0,until-time.time()-15)
                d=device.run(command(config['uid'],files,digest,cursor,left,launch,stop))
                prev=cursor
                cursor=record(db,d['rows'],digest,cursor)
                fields=(fields or 0)+sum(r['compared_fields'] for r in d['rows'])
                if prev!=cursor:
                    last=time.monotonic()
                    status['last_progress']=iso(time.time())
                launch=not d['active']
                status.update(state='running' if d['active'] else 'recovering',batches=cursor-FIRST,
                              cases=(cursor-FIRST)*COUNT,compared_fields=fields,failures=0,
                              last_contact=iso(time.time()),last_index=cursor-1)
                if d['failure']:
                    gpu.save(folder/'failure.json',d['failure'])
                    status['state']='numerical_or_worker_failure'
                    return
                if d['active'] and time.monotonic()-last>600:
                    status.update(state='stalled')
                if stop:
                    if not d['active']: break
                    status.update(state='stopping')
                reports=0
        except (RuntimeError, OSError, TimeoutError, gpu.subprocess.SubprocessError,
                json.JSONDecodeError, KeyError) as exc:
            reports+=1
            note=str(exc).lower()
            reason=next((x for x in ('quota','timeout','not found','curl','permission','invalid_grant')
                         if x in note),type(exc).__name__)
            status.update(state='reconnecting',last_error=reason,failures=reports)
            device=None
            delay=min(240,70*reports)
        with (folder/'progress.jsonl').open('a',encoding='utf8') as log:
            log.write(json.dumps(status.copy())+'\n')
        time.sleep(max(0,min(delay,until-time.time())))
    status.update(state='stopped' if (folder/'STOP').exists() else 'finished')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--pool',type=Path,required=True)
    p.add_argument('--ticket',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--replace-once',action='store_true')
    a=p.parse_args()
    sys.path.insert(0,str(a.pool.resolve(strict=True)))
    import nodepool
    folder=a.out.resolve()
    folder.mkdir(exist_ok=True,parents=True)
    with (folder/'resident.lock').open('a+b') as lock:
        if os.name=='nt':
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        state=dict(pid=os.getpid(),state='starting')
        done=threading.Event()
        def beat():
            while True:
                closing=done.is_set()
                try:
                    gpu.save(folder/'heartbeat.json',dict(state.copy(),heartbeat=iso(time.time())))
                except OSError: pass
                if closing: return
                done.wait(15)
        watcher=threading.Thread(target=beat,daemon=True)
        watcher.start()
        try:
            monitor(nodepool,a.ticket,folder,state,a.replace_once)
        except Exception as e:
            state.update(state='failed',error=type(e).__name__)
            raise
        finally:
            done.set()
            watcher.join()


if __name__=='__main__':
    main()
