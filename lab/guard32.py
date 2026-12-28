"""Bounded collection of Qwen training results. Never creates or replaces a runtime."""
import argparse
import base64
import ctypes
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import uuid
import zlib
from .guard31 import bind,atomic,write,iso

REMOTE="""
import base64,hashlib,json,subprocess,time,zlib,os
from pathlib import Path
d=Path('/content/ss_galaxy32')
assert json.loads((d/'window.json').read_bytes())==expected
if stop:(d/'STOP').touch()
p=Path('/proc')/(d/'pid').read_text()
try:
    active=(p/'cwd').resolve(strict=True)==d and b'galaxy32.py' in (p/'cmdline').read_bytes()
except OSError:
    active=False
gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total,memory.used,utilization.gpu','--format=csv,noheader,nounits']).decode().strip().split(', ')
with (d/'history.jsonl').open('rb') as f:
    f.seek(offset)
    raw=f.read(256000)
raw=raw[:raw.rfind(b'\\n')+1]
def encode(b):
    return base64.b64encode(zlib.compress(b,1)).decode()
r=dict(active=active,stop=(d/'STOP').exists(),gpu=gpu,log=encode(raw),
       latest=json.loads((d/'latest.json').read_bytes()),mtime=int((d/'latest.json').stat().st_mtime))
if store or not active or half:
    a=d/'export32'
    if not half or not a.exists():
        tmp=d/'export32.tmp'
        tmp.write_bytes((d/'adapter.safetensors').read_bytes())
        tmp.replace(a)
    b=a.read_bytes()
    n=int.from_bytes(b[:8],'little')
    r['part']=dict(index=int(json.loads(b[8:8+n])['__metadata__']['index']),
                   digest=hashlib.sha256(b).hexdigest(),size=len(b),offset=half,
                   data=encode(b[half:half+340000]))
print(json.dumps(r))
"""


def unpack(s):
    return zlib.decompress(base64.b64decode(s,validate=True))


def accept(root,response,offset):
    if 'A100' not in response['gpu'][0] or int(response['gpu'][1])!=40960:
        raise ValueError('GPU changed')
    block=unpack(response['log'])
    file=root/'history.jsonl'
    if block:
        if not block.endswith(b'\n'):
            raise ValueError('Partial JSON record')
        previous=file.read_bytes() if file.exists() else b''
        if len(previous)!=offset:
            raise ValueError('Unexpected cursor')
        seq=previous.splitlines()
        last=json.loads(seq[-1])['index'] if seq else 0
        for b in block.splitlines():
            row=json.loads(b)
            if row['index']!=last+1 or row['parity']>.005:
                raise ValueError('Round discontinuity or activation mismatch')
            last+=1
        atomic(file,previous+block)
    if 'part' in response:
        p=response['part']
        stage=root/'pending'
        if p['offset']==0:
            atomic(stage,unpack(p['data']))
        else:
            b=stage.read_bytes()+unpack(p['data'])
            if len(b)!=p['size'] or hashlib.sha256(b).hexdigest()!=p['digest']:
                stage.unlink()
                raise ValueError('Transfer mismatch')
            hdr=json.loads(b[8:8+int.from_bytes(b[:8],'little')])
            if len(hdr)!=17 or int(hdr['__metadata__']['index'])!=p['index']:
                raise ValueError('Adapter header')
            path=root/('qwen-%06d.safetensors'%p['index'])
            atomic(path,b)
            write(root/'local.json',dict(index=p['index'],sha256=p['digest'],time=time.time(),file=path.name))
            stage.unlink()


def collect(pool,root,ui):
    cfg=json.loads((root/'binding.json').read_bytes())
    window=json.loads((root/'window.json').read_bytes())
    if not 0<window['deadline']-window['start']<=86400:
        raise ValueError('Training window')
    state=dict(pid=os.getpid(),model='Qwen3-4B-Instruct-2507',method='LoRA group RL',
               state='connecting',start=iso(window['start']),deadline=iso(window['deadline']),errors=0)
    session=None
    log=root/'history.jsonl'
    local=root/'local.json'
    pending=root/'pending'
    while time.time()<window['deadline']+900:
        delay=78
        try:
            if session is None:
                session=bind(pool,cfg['identity'])
            half=pending.stat().st_size if pending.exists() else 0
            saved=json.loads(local.read_bytes()) if local.exists() else {'time':0}
            stop=(root/'STOP').exists()
            offset=log.stat().st_size if log.exists() else 0
            script=(f'expected={window!r}\nstore={time.time()-saved["time"]>600}\n'
                    f'half={half}\noffset={offset}\nstop={stop}\n'+REMOTE)
            r=pool.call('execute_code',session=session,executionId=str(uuid.uuid4()),code=script)
            if r.get('executionError') or r.get('done') is False:
                raise RuntimeError('Incomplete request')
            row=json.loads(r['stdout'])
            accept(root,row,offset)
            active=row['active']
            status='running' if active else 'interrupted'
            if active and time.time()-row['mtime']>600:
                status='stalled'
            if row['stop']:
                status='stopping' if active else 'stopped'
            elif not active and time.time()>window['deadline']-100:
                status='finished'
            state.update(state=status,latest=row['latest'],gpu=row['gpu'],last_contact=iso(time.time()),
                         last_progress=iso(row['mtime']),errors=0,
                         local_checkpoint=json.loads(local.read_bytes())['index'] if local.exists() else None)
            state.pop('error',None)
            write(ui,state)
            if not active and not pending.exists() and not unpack(row['log']):
                return
            if pending.exists():
                delay=25
        except Exception as e:
            session=None
            state.update(state='disconnected',errors=state['errors']+1,error=type(e).__name__,checked=iso(time.time()))
            write(ui,state)
            delay=90
            if type(e) is LookupError and state['errors']>=3:
                return
        for _ in range(delay):
            time.sleep(1)
            if (root/'STOP').exists() and state['state']=='running':
                break
    state.update(state='monitor_window_closed')
    write(ui,state)


def main():
    import msvcrt
    parser=argparse.ArgumentParser()
    for name in ['pool','folder','ui']:
        parser.add_argument('--'+name,type=Path,required=True)
    a=parser.parse_args()
    sys.path.insert(0,str(a.pool.resolve()))
    import nodepool
    with (a.folder/'collector.lock').open('a+b') as f:
        f.seek(0)
        msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        k=ctypes.WinDLL('kernel32')
        k.SetThreadExecutionState.argtypes=[ctypes.c_uint32]
        k.SetThreadExecutionState.restype=ctypes.c_uint32
        awake=k.SetThreadExecutionState(0x80000001)
        try:
            collect(nodepool,a.folder,a.ui)
        finally:
            if awake:
                k.SetThreadExecutionState(0x80000000)


if __name__=='__main__':
    main()
