"""Collect real training progress from one already-running job. No allocation API."""
import argparse
import base64
import ctypes
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid
import zipfile
import io
import zlib

REMOTE="""
from pathlib import Path
import base64,hashlib,json,os,time,subprocess,zlib
d=Path('/content')/uid
def collect():
    if not (d/'window.json').exists():
        return {'missing':True}
    w=json.loads((d/'window.json').read_bytes())
    if w!=expected:
        return {'missing':True}
    if stop:
        (d/'STOP').touch()
    pid=(d/'pid').read_text()
    proc=Path('/proc')/pid
    try:
        live=(proc/'cwd').resolve(strict=True)==d.resolve() and b'refine31.py' in (proc/'cmdline').read_bytes()
    except OSError:
        live=False
    def read(name):
        return json.loads((d/name).read_bytes())
    gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total,memory.used,utilization.gpu','--format=csv,noheader,nounits']).decode().strip().split(', ')
    ck=read('checkpoint.json')
    latest=read('latest.json')
    with (d/'progress.jsonl').open('rb') as f:
        f.seek(offset)
        data=f.read(384000)
    data=data[:data.rfind(b'\\n')+1]
    report=dict(active=live,latest=latest,gpu=gpu,checkpoint=ck['index'],
        last_write=int((d/'latest.json').stat().st_mtime),
        history=base64.b64encode(zlib.compress(data)).decode(),offset=offset+len(data),
        stop=(d/'STOP').exists(),failed=not live and (d/'log').stat().st_size>0)
    if (save or not live) and ck['index']>stored:
        files={k:(d/k).read_bytes() for k in ['resume.pt','best.safetensors']}
        if ck==read('checkpoint.json'):
            report['files']={k:[hashlib.sha256(v).hexdigest(),base64.b64encode(zlib.compress(v,1)).decode()] for k,v in files.items()}
    return report
print(json.dumps(collect(),allow_nan=False))
"""


def atomic(path,data):
    tmp=path.with_suffix(path.suffix+'.part')
    tmp.write_bytes(data)
    tmp.replace(path)


def write(path,x):
    atomic(path,json.dumps(x,allow_nan=False,indent=2).encode())


def bind(pool,identity):
    if not re.fullmatch('[0-9a-f]{64}',identity):
        raise ValueError('Missing full runtime fingerprint')
    found=[r for r in pool.query() if hashlib.sha256(r['name'].encode()).hexdigest()==identity]
    if len(found)!=1 or found[0].get('runtimeSpec',{}).get('accelerator')!='A100':
        raise LookupError('Pinned A100 unavailable')
    return found[0]['name']+'/sessions/steward31'


def command(uid,window,offset,stored,save,stop):
    if not re.fullmatch('steward31_[a-f0-9]{12}',uid) or window['deadline']-window['start']!=86400:
        raise ValueError('Wrong training window')
    return (f'uid={uid!r}\nexpected={window!r}\noffset={offset}\nstored={stored}\n'
            f'save={bool(save)}\nstop={bool(stop)}\n'+REMOTE)


def receive(folder,row,offset):
    if row.get('missing'):
        raise LookupError('Wrong remote job')
    gpu=row['gpu']
    if not ('A100' in gpu[0] and int(gpu[1])==40960):
        raise LookupError('Unexpected hardware')
    if 'files' in row:
        if set(row['files'])!={'best.safetensors','resume.pt'}:
            raise ValueError('Incomplete snapshot')
        blobs={}
        for key,(digest,encoded) in row['files'].items():
            data=zlib.decompress(base64.b64decode(encoded,validate=True))
            if hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError('Checkpoint digest mismatch')
            blobs[key]=data
        with zipfile.ZipFile(io.BytesIO(blobs['resume.pt'])) as z:
            if z.testzip() is not None or not any(k.endswith('/data.pkl') for k in z.namelist()):
                raise ValueError('Invalid training checkpoint')
        b=blobs['best.safetensors']
        n=int.from_bytes(b[:8],'little')
        tensors=json.loads(b[8:8+n])
        if max(v['data_offsets'][1] for k,v in tensors.items() if k!='__metadata__')!=len(b)-8-n:
            raise ValueError('Truncated weights')
        # Double-buffer saves so a process exit never destroys the current recovery point.
        index=int(row['checkpoint'])
        current=folder/'local.json'
        slot=1-json.loads(current.read_bytes())['slot'] if current.exists() else 0
        for key,data in blobs.items():
            atomic(folder/(str(slot)+'-'+key),data)
        write(current,dict(index=index,slot=slot,time=int(time.time()),
                           hashes={k:v[0] for k,v in row['files'].items()}))
    history=zlib.decompress(base64.b64decode(row['history'],validate=True))
    if offset+len(history)!=row['offset'] or (history and not history.endswith(b'\n')):
        raise ValueError('Bad log cursor')
    rows=history.splitlines()
    if rows:
        last=0
        if offset:
            with (folder/'progress.jsonl').open('rb') as stream:
                stream.seek(max(0,offset-32768))
                last=json.loads(stream.read().splitlines()[-1])['index']
        for raw in rows:
            last+=1
            if json.loads(raw)['index']!=last:
                raise ValueError('Missing or duplicated round')
    with (folder/'progress.jsonl').open('ab') as out:
        if out.tell()!=offset:
            raise ValueError('Concurrent writer')
        out.write(history)


def iso(t):
    return datetime.datetime.fromtimestamp(t).astimezone().isoformat(timespec='seconds')


def watch(folder,ui,pool):
    cfg=json.loads((folder/'binding.json').read_bytes())
    w=json.loads((folder/'window.json').read_bytes())
    end=w['deadline']
    report=dict(pid=os.getpid(),device=cfg['identity'][:12],start=iso(w['start']),
                deadline=iso(end),state='connecting',errors=0)
    write(ui,report)
    session=None
    local=folder/'local.json'
    progress=folder/'progress.jsonl'
    while time.time()<end+600:
        stop=(folder/'STOP').exists()
        try:
            saved=json.loads(local.read_bytes()) if local.exists() else dict(index=0,time=0)
            offset=progress.stat().st_size if progress.exists() else 0
            if session is None:
                session=bind(pool,cfg['identity'])
            code=command(cfg['uid'],w,offset,saved['index'],stop or time.time()-saved['time']>=300,stop)
            r=pool.call('execute_code',session=session,executionId=str(uuid.uuid4()),code=code)
            if r.get('executionError') or not r.get('stdout') or r.get('done') is False:
                raise RuntimeError('No verified response')
            row=json.loads(r['stdout'])
            receive(folder,row,offset)
            now=time.time()
            latest=row['latest']
            state='running' if row['active'] else 'interrupted'
            if row['active'] and now-row['last_write']>300:
                state='stalled'
            if row['stop']:
                state='stopping' if row['active'] else 'stopped'
            if not row['active'] and now>=end-40 and not row['failed']:
                state='finished'
            report.update(state=state,errors=0,last_contact=iso(now),gpu=row['gpu'],
                          latest=latest,progress_time=iso(row['last_write']),
                          training_alive=row['active'],local_log_bytes=row['offset'],
                          local_checkpoint=json.loads(local.read_bytes())['index'] if local.exists() else 0)
            report.pop('error',None)
            write(ui,report)
            if not row['active'] and offset==row['offset']:
                return
        except (ValueError,RuntimeError,LookupError,OSError,subprocess.SubprocessError,
                zipfile.BadZipFile,zlib.error,TypeError,ArithmeticError) as e:
            session=None
            report.update(state='disconnected',error=type(e).__name__,errors=report['errors']+1,
                          checked=iso(time.time()))
            write(ui,report)
            if type(e) is LookupError and report['errors']>=3:
                return
        for _ in range(75 if not report['errors'] else 120):
            time.sleep(1)
            if not stop and (folder/'STOP').exists():
                break
    report.update(state='monitor_window_closed')
    write(ui,report)


def main():
    import msvcrt
    parser=argparse.ArgumentParser()
    for k in ['pool','folder','ui']:
        parser.add_argument('--'+k,required=True,type=Path)
    args=parser.parse_args()
    sys.path.insert(0,str(args.pool.resolve()))
    import nodepool
    with (args.folder/'guard.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        kernel=ctypes.WinDLL('kernel32')
        kernel.SetThreadExecutionState.argtypes=[ctypes.c_uint32]
        kernel.SetThreadExecutionState.restype=ctypes.c_uint32
        awake=kernel.SetThreadExecutionState(0x80000001)
        try:
            watch(args.folder,args.ui,nodepool)
        finally:
            if awake:
                kernel.SetThreadExecutionState(0x80000000)


if __name__=='__main__':
    main()
