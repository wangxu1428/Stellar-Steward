"""One-shot Colab L4 allocation and finite, checkpointed differential worker.

Use a trusted local nodepool adapter. Never sends saves, private paths or
the user's corpus. No scheduling, idle events, billing changes or auto-refills.
"""
import argparse
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
import zlib
from research import sweep14 as sweep

KEY = 'sstlab14'
ROOT = Path(__file__).resolve().parents[1]/'research'
SPEC = dict(variant='VARIANT_GPU',shape='SHAPE_STANDARD',accelerator='L4')


def save(path, body):
    tmp = path.with_suffix('.writing')
    tmp.write_text(json.dumps(body,allow_nan=False,indent=2),'utf8')
    tmp.replace(path)


def allocate(pool, ticket):
    if ticket.exists() or pool.query():
        raise ValueError('Existing ticket or active runtime. No new request.')
    options = pool.call('list_runtime_specs')['runtimeSpecs']
    if not any(x.get('key') == SPEC and x.get('eligible') is True for x in options):
        raise ValueError('No eligible L4')
    info = dict(runtimeId='steward-l4-'+uuid.uuid4().hex[:10],requestId=str(uuid.uuid4()),
                runtime={'runtimeSpec':SPEC})
    with ticket.open('x') as stream:
        json.dump(info,stream)
    try:
        pool.call('create_runtime',**info)
    finally:
        if not any(x['name']=='runtimes/'+info['runtimeId'] and x['runtimeSpec']==SPEC for x in pool.query()):
            raise RuntimeError('Allocation unconfirmed. Inspect provider before any new request.')


class Device:
    def __init__(self,pool,ticket):
        info=json.loads(ticket.read_bytes())
        self.name='runtimes/'+info['runtimeId']
        if not info['runtimeId'].startswith('steward-l4-') or info['runtime']['runtimeSpec']!=SPEC:
            raise ValueError('Not a steward ticket')
        self.pool=pool
        self.identity=hashlib.sha256(self.name.encode()).hexdigest()
        self.check()
        self.session=self.name+'/sessions/'+KEY
        if not any(x['name']==self.session for x in pool.call('list_sessions',parent=self.name).get('sessions',[])):
            if pool.call('create_session',parent=self.name,sessionId=KEY)['name']!=self.session:
                raise RuntimeError('Wrong session')

    def check(self):
        row=self.pool.call('get_runtime',name=self.name)
        if row['name']!=self.name or row['runtimeSpec']!=SPEC:
            raise RuntimeError('Wrong device')

    def run(self,code):
        r=self.pool.call('execute_code',session=self.session,executionId=str(uuid.uuid4()),code=code)
        if (r.get('executionError') or r.get('done') is False or
                r.get('state') in ('RUNNING','PENDING','FAILED','CANCELLED','QUEUED')):
            raise RuntimeError('Worker call failed')
        return json.loads(r['stdout'].strip())


PREAMBLE = """
from pathlib import Path
import json,sys,subprocess,zlib,base64,os
"""
START = """
if not folder.exists():
    folder.mkdir()
    for key,value in json.loads(zlib.decompress(base64.b64decode(pack))).items():
        (folder/key).write_bytes(value.encode('utf8'))
    with (folder/'stderr').open('xb') as f:
        job=subprocess.Popen([sys.executable,'-B','sweep14.py',*argv],cwd=folder,
            stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
    (folder/'pid').write_text(str(job.pid))
print(json.dumps(folder.is_dir()))
"""
READ = """
if stop and folder.exists():
    (folder/'stop').touch()
rows=[]
for i in range(cursor,min(end,cursor+16)):
    p=folder/f'{i}.json'
    if not p.exists():break
    rows.append(json.loads(p.read_bytes()))
pid=int((folder/'pid').read_text())
proc=Path('/proc')/str(pid)
try:
    active=(proc/'cwd').resolve(strict=True)==folder.resolve() and b'sweep14.py' in (proc/'cmdline').read_bytes()
except OSError:
    active=False
print(json.dumps(dict(active=active,rows=rows,err=(folder/'stderr').stat().st_size,
    failure=[s for s in (folder/'stderr').read_text(errors='replace').splitlines()[-3:] if
    s.startswith(('ModuleNotFoundError:', 'ValueError:', 'RuntimeError:', 'ImportError:', 'AssertionError:'))])))
"""


def resume(root, total, count, digest):
    for i in range(total):
        dest=root/f'{i}.json'
        if not dest.is_file():
            return i
        row=json.loads(dest.read_bytes())
        sweep.validate(row,i,count)
        if row['revision']!=digest:
            raise ValueError('Source changed. Use a new results directory.')
    return total


def run(device, root, total, count, interval=60):
    if type(total) is not int or not 1<=total<=300 or not 5<=interval<=120:
        raise ValueError('Unsupported limits')
    sweep.case(0,count)
    files=sweep.sources(ROOT)
    digest=sweep.revision(files)
    i=resume(root,total,count,digest)
    if i==total or (root/'STOP').exists():
        return
    spec=dict(revision=digest,total=total,count=count)
    manifest=root/'job.json'
    if manifest.exists() and json.loads(manifest.read_bytes())!=spec:
        raise ValueError('Job changed. Use a new results directory.')
    save(manifest,spec)
    job=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()[:22]
    prefix=PREAMBLE+f"folder=Path('/content/sst_{job}')\n"
    pack=base64.b64encode(zlib.compress(json.dumps({k:v.decode('utf8')
           for k,v in files.items()}).encode())).decode()
    begin=time.monotonic()
    latest=begin
    retries=0
    def pulse(status,**extra):
        h=dict(status=status,completed=i,total=total,scenarios=i*count,device=device.identity[:10],
               pid=os.getpid(),time=datetime.datetime.now(datetime.timezone.utc).isoformat(),**extra)
        save(root/'heartbeat.json',h)
        print(json.dumps(h),flush=True)
    pulse('starting')
    try:
        device.run(prefix+f"pack={pack!r}\nargv={[str(i),str(total),str(count),digest]!r}\n"+START)
    except Exception:
        # A failed response is not evidence of a failed launch. Reconcile by reading.
        pulse('checking_launch')
    while True:
        stop=(root/'STOP').exists() or time.monotonic()-begin>3600
        try:
            device.check()
            d=device.run(prefix+f"cursor={i}\nend={total}\nstop={stop}\n"+READ)
            retries=0
        except Exception:
            retries+=1
            pulse('disconnected' if retries>=3 else 'retrying',attempt=retries)
            if retries>=3:
                raise
            time.sleep(max(interval,60))
            continue
        for row in d['rows']:
            try:
                sweep.validate(row,i,count)
                if row['revision']!=digest:
                    raise ValueError('Source mismatch')
            except ValueError:
                save(root/'failure.json',row)
                pulse('failed')
                raise
            save(root/f'{i}.json',row)
            i+=1
            latest=time.monotonic()
        if i==total:
            pulse('complete',compared_fields=sum(sweep.WIDTH[k%3]*count for k in range(total)))
            return
        if len(d['rows'])==16:
            continue
        if stop and not d['active']:
            pulse('stopped')
            return
        if not d['active'] or time.monotonic()-latest>360:
            pulse('incomplete',error_bytes=d['err'])
            if d['failure']:
                print(str(d['failure'])[:280])
            raise RuntimeError('Worker inactive or stalled. Preserve receipts.')
        pulse('stopping' if stop else 'running')
        time.sleep(interval)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--pool',type=Path,required=True,help='trusted adapter directory')
    p.add_argument('--ticket',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--allocate',action='store_true',help='one explicit allocation only')
    p.add_argument('--batches',type=int,default=6)
    p.add_argument('--count',type=int,default=8192)
    p.add_argument('--interval',type=int,default=60)
    a=p.parse_args()
    if not 1<=a.batches<=300:
        p.error('batches outside 1..300')
    sweep.case(a.batches-1,a.count)
    if not 5<=a.interval<=120:
        p.error('interval outside 5..120')
    sys.path.insert(0,str(a.pool.resolve(strict=True)))
    import nodepool
    a.out.mkdir(exist_ok=True,parents=True)
    with (a.out/'monitor.lock').open('a+b') as lock:
        if os.name=='nt':
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if a.allocate:
            allocate(nodepool,a.ticket)
        run(Device(nodepool,a.ticket),a.out,a.batches,a.count,a.interval)


if __name__=='__main__':
    main()
