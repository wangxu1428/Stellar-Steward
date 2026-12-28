"""One licensed client per dedicated offline lab directory.

The engine must already be present. Nothing here downloads game data, manages
a storefront, edits an installation, sends keys or addresses an existing PID.
"""
from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import time
import uuid

from . import attrition, observer, program, reconcile
from .queueing import Queue, StaleLease
from .saveinfo import inspect_save


class ExperimentError(RuntimeError):
    pass


def utc():
    return datetime.now(timezone.utc).isoformat()


def digest(file):
    with Path(file).open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()


def write(path,data):
    with Path(path).open('x',encoding='utf8',newline='\n') as f:
        json.dump(data,f,ensure_ascii=False,allow_nan=False,indent=2)
        f.write('\n')


def local(path, *, directory=False):
    path=Path(path).absolute()
    st=path.lstat()
    if (st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT if os.name=='nt' else path.is_symlink()):
        raise ValueError('An owned lab path cannot be a link')
    if not (stat.S_ISDIR if directory else stat.S_ISREG)(st.st_mode):
        raise ValueError('Unexpected path type')
    if path.resolve(strict=True)!=path:
        raise ValueError('Lab paths must be direct')
    return path


def _installation(node):
    node=local(node,directory=True)
    game=local(node/'bin',directory=True)
    exe=local(game/('stellaris.exe' if os.name=='nt' else 'stellaris'))
    if not (game/'common/defines/00_defines.txt').is_file() or not (game/'events').is_dir():
        raise ValueError('Expected an existing, dedicated Stellaris layout')
    if not str(node).isascii() or '\n' in str(node) or '\r' in str(node):
        raise ValueError('Use an ASCII node path for userdir.txt')
    return node,game,exe


def initialize(node):
    """Opt in a dedicated node. Never point this at the player installation."""
    node,game,exe=_installation(node)
    if any(os.path.lexists(game/x) for x in ('userdir.txt','../.sst-node.json')):
        raise ValueError('A new node cannot have an existing userdir or marker')
    if any(os.path.lexists(node/k) for k in ('profiles','seeds','.running')):
        raise ValueError('Choose an empty lab workspace with only the dedicated bin')
    for k in ('profiles','seeds'):
        (node/k).mkdir(mode=0o700)
    mark=dict(schema=1,root=str(node),version=program.VERSION,exe_hash=digest(exe))
    write(node/'.sst-node.json',mark)
    return mark['exe_hash']


def installed(node):
    node,game,exe=_installation(node)
    for name in ('profiles','seeds'):local(node/name,directory=True)
    mark=json.loads(local(node/'.sst-node.json').read_text('utf8'))
    if mark!=dict(schema=1,root=str(node),version=program.VERSION,exe_hash=digest(exe)):
        raise ExperimentError('Wrong node or changed executable')
    return node,game,exe,mark['exe_hash']


def install_seed(node,source):
    node,_,_,_=installed(node)
    source=local(source)
    data=inspect_save(source,expected_version=program.VERSION)
    key=data['sha256']
    program.check_input(data,'steady',dict(baseline=key,months=2,replicate=0,controller='passive',random='saved'))
    target=node/'seeds'/(key+'.sav')
    if not os.path.lexists(target):
        with source.open('rb') as src, target.open('xb') as dst:shutil.copyfileobj(src,dst)
    if digest(local(target))!=key:raise ExperimentError('Input changed during seed import')
    return key


@contextmanager
def _exclusive(node):
    # On an interrupted host, leave a visible lock for local owner inspection.
    lock=node/'.running'
    try:
        with lock.open('x',encoding='ascii') as handle:handle.write(str(os.getpid()))
    except FileExistsError:
        raise ExperimentError('Dedicated worker already in use or interrupted') from None
    try:
        yield
    finally:
        if not os.path.lexists(node/'bin/userdir.txt'):
            local(lock).unlink()


def _ensure_idle():
    if os.name=='nt':
        cmd=[os.path.join(os.environ['SystemRoot'],'System32','tasklist.exe'),'/FI','IMAGENAME eq stellaris.exe','/FO','CSV','/NH']
        check=subprocess.run(cmd,capture_output=True,timeout=20,creationflags=subprocess.CREATE_NO_WINDOW,check=True)
        busy=b'"stellaris.exe"' in check.stdout.lower()
    else:
        if not os.getenv('DISPLAY') and not os.getenv('WAYLAND_DISPLAY'):
            raise ExperimentError('An authorized display session is required')
        busy=any(file.read_text(errors='replace').strip()=='stellaris'
                 for file in Path('/proc').glob('[0-9]*/comm') if file.exists() and os.access(file,os.R_OK))
    if busy:raise ExperimentError('A game is already running, this node cannot launch a second client')


def _start(exe,flags):
    options=dict(cwd=str(exe.parent),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                 stderr=subprocess.DEVNULL,shell=False)
    if os.name=='nt':
        info=subprocess.STARTUPINFO()
        info.dwFlags|=subprocess.STARTF_USESHOWWINDOW
        info.wShowWindow=subprocess.SW_HIDE
        options['startupinfo']=info
    return subprocess.Popen([str(exe),*flags],**options)


def _stop(process):
    if process.poll() is not None:return 'exited'
    if os.name=='nt':
        # Close only top-level windows belonging to the still-live Popen child.
        import ctypes as c
        from ctypes import wintypes as w
        u=c.windll.user32
        proc=c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
        @proc
        def close(hwnd,_):
            owner=w.DWORD()
            u.GetWindowThreadProcessId(w.HWND(hwnd),c.byref(owner))
            if owner.value==process.pid and process.poll() is None:
                u.PostMessageW(w.HWND(hwnd),0x0010,0,0)
            return True
        u.EnumWindows(close,0)
    else:
        process.terminate()
    try:
        process.wait(8)
        return 'closed'
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(20)
        return 'stopped_after_grace'


class Journal:
    """Consume only complete log records. Seal the net forecast as each arrives.

    Each record exposes whether the next frame had *already* reached this
    reader's current buffer. Even an early receipt cannot prove which tick the
    game had reached internally. The prelaunch rule hash is authoritative.
    """
    def __init__(self,profile,plan):
        self.profile=profile
        self.plan=plan
        self.offset=0
        self.pending=[]
        self.done=False
        self.loss=None
        self.seen=0
        self.phase='startup'
        self.late=0
        self.last=None
        self.started=time.monotonic()
        self.changed=self.started
        self.markers=[]
        self.ended_at=None
        self.file=profile/'forecasts.jsonl'
        self.file.touch(exist_ok=False)
        self.panel=None
        from .panel17 import Checkpoints
        self.checkpoints=Checkpoints() if plan.get('checkpoint_mirror')==1 else None
        if 'panel_rule' in plan:
            from .panel17 import LivePanel
            self.panel=LivePanel(profile,plan)

    def read(self):
        log=self.profile/'logs/game.log'
        if not log.exists():return
        if log.stat().st_size<self.offset:raise ExperimentError('Log was truncated')
        with log.open('rb') as stream:
            stream.seek(self.offset)
            batch=stream.read(8*1024*1024)
        if b'\n' not in batch:
            if len(batch)==8*1024*1024:raise ExperimentError('Abnormally long log line')
            return
        raw=batch[:batch.rfind(b'\n')+1]
        self.offset+=len(raw)
        tag=self.plan['run_id']
        lines=raw.decode('utf8','replace').splitlines()
        if self.checkpoints:
            lines=list(self.checkpoints.merge(lines))
        if self.panel is not None:
            self.panel.consume(lines)
        remaining=sum('SSTOBS|' in x and '|BEGIN|' in x for x in lines)
        for line in lines:
            if 'SST_ATTRITION|' in line and '|END_LOSS|' in line:
                loss,=attrition.parse_attrition(line,tag)
                if self.loss or loss['kind']!='END_LOSS':raise ExperimentError('Unexpected destruction marker')
                if self.done and (not self.markers or self.markers[-1]['phase']!='END'
                                  or self.markers[-1]['date']!=loss['date']):
                    raise ExperimentError('Loss outside terminal date')
                self.loss=loss['date']
                self.ended_at=time.monotonic()
                self.done=True
            if 'SSTLAB|' in line:
                entry=line.partition('SSTLAB|')[2].strip().split('|')
                if len(entry)!=4 or entry[:2]!=['1',tag]:
                    raise ExperimentError('Mixed telemetry')
                self.markers.append(dict(phase=entry[2],date=entry[3],
                                         seconds=round(time.monotonic()-self.started,3)))
                self.phase=entry[2]
                if self.phase=='END':
                    # The last settlement marker and destruction callback may
                    # appear in either order. Keep the loss in both cases.
                    if self.done and (self.loss!=entry[3] or any(m['phase']=='END' for m in self.markers[:-1])):
                        raise ExperimentError('Duplicate end or wrong loss date')
                    self.ended_at=time.monotonic()
                    self.done=True
            if 'SSTOBS|' not in line:continue
            if '|BEGIN|' in line:remaining-=1
            self.pending.append(line)
            if not line.rstrip().endswith('|END'):
                if len(self.pending)>100:raise ExperimentError('Missing settlement end')
                continue
            frame,=observer.parse_log('\n'.join(self.pending),tag)
            self.pending.clear()
            self.seen+=1
            self.changed=time.monotonic()
            self.last=frame['date']
            if program.day(self.last)>=self.plan['stop']:continue
            p=reconcile.freeze_prediction(frame,run_id=tag)
            record=dict(prediction=p,received=utc(),next_in_buffer=remaining>0)
            if 'prior' in self.plan:
                from .bills16 import shadow
                record['shadow']=shadow(frame,self.plan['prior'],tag)
            if 'commission' in self.plan:
                from .commission16 import forecast
                record['commission']=forecast(frame,self.plan)
            self.late+=int(remaining>0)
            with self.file.open('a',encoding='utf8',newline='\n') as stream:
                stream.write(json.dumps(record,
                                        allow_nan=False,separators=(',',':'))+'\n')

    def wait(self,process,*,boot=240,idle=180,total=10800,heartbeat=None):
        while True:
            self.read()
            now=time.monotonic()
            if self.done and now-self.ended_at>=3:break
            if process.poll() is not None:
                self.read()
                if not self.done:raise ExperimentError('Game exited before completion')
                break
            if heartbeat is not None:heartbeat()
            if now-self.started>total:raise ExperimentError('Runtime limit')
            if (not self.seen and now-self.started>boot) or (self.seen and now-self.changed>idle):
                raise ExperimentError('No new settlements before timeout')
            time.sleep(0.15 if self.seen else 0.4)


def execute(node,template,params,*,steward=None,heartbeat=None,total=10800,tag=None,orders_from=None,monthly=False):
    """One synchronous run. Hold the node across preparation, play and audit."""
    node,game,exe,build=installed(node)
    with _exclusive(node):
        program.check_job(template,params)
        _ensure_idle()
        source=local(node/'seeds'/(params['baseline']+'.sav'))
        tag=tag or 'r'+uuid.uuid4().hex[:20]
        if not program._ID.fullmatch(tag):raise ValueError('Invalid tag')
        profile=node/'profiles'/tag
        if orders_from is not None:
            if template!='orders' or tag==orders_from:
                raise ValueError('Expected a separate orders calibration run')
            from .bills16 import prior
            model=prior(node,orders_from,params)
            if model['build']!=build:
                raise ExperimentError('Prior used a different game build')
        plan=program.prepare(profile,source,tag,template,params,steward=steward,game=game,monthly=monthly)
        if orders_from is not None:
            plan['prior']=model
            from .commission16 import learn
            production=learn(node,model)
            if production:
                plan['commission']=production
            local(profile/'plan.json').write_text(json.dumps(plan,indent=2),encoding='utf8')
        flags=program.arguments(plan)
        receipt={'run_id':tag,'opened':utc(),'build_hash':build,'flags':flags,
                 'plan_hash':digest(profile/'plan.json'),'rule_hash':digest(reconcile.__file__),
                 'commands_hash':digest(profile/'commands_at_date.txt'),'rule':'net'}
        write(profile/'launch.json',receipt)
        journal=Journal(profile,plan)
        if monthly:
            from .archive24 import BackgroundPoll, Capture
            sampler=Capture(profile,params['months'])
            prior_heartbeat=heartbeat
            def heartbeat():
                if prior_heartbeat is not None:
                    prior_heartbeat()
                tick()
        marker=game/'userdir.txt'
        dest=profile.as_posix().encode('ascii')
        with marker.open('xb') as output:output.write(dest)
        process=None
        reason='not_started'
        elapsed=time.monotonic()
        try:
            process=_start(exe,flags)
            write(profile/'child.json',{'pid':process.pid,'launch':utc()})
            if monthly:
                with BackgroundPoll(sampler.poll) as tick:
                    journal.wait(process,heartbeat=heartbeat,total=total)
                heartbeat=prior_heartbeat
            else:
                journal.wait(process,heartbeat=heartbeat,total=total)
        finally:
            if process is not None:reason=_stop(process)
            if local(marker).read_bytes()!=dest:raise ExperimentError('Profile marker changed')
            marker.unlink()
            journal.read()
            write(profile/'session.json',dict(complete=journal.done,loss=journal.loss,last=journal.last,phase=journal.phase,
                    markers=journal.markers,observations=journal.seen,late=journal.late,closure=reason,
                    exit_code=process.poll() if process is not None else None,
                    elapsed=round(time.monotonic()-elapsed,3),closed=utc()))
        if not (profile/'logs/system.log').is_file():raise ExperimentError('Missing isolated system log')
        if heartbeat is not None:heartbeat()
        if monthly:
            sampler.finish()
        from .audit import audit
        result=audit(profile)
        write(profile/'result.json',result)
        # Post-run diagnostic only. Keep incomplete timers out of the strategy score.
        from .perf45 import collect
        write(profile/'performance.json',collect(profile,plan))
        return result


def work_once(node,queue:Queue,worker:str,**options):
    with _exclusive(installed(node)[0]):_ensure_idle()
    lease=queue.claim(worker)
    if lease is None:return None
    at=time.monotonic()
    def heartbeat():
        nonlocal lease,at
        if time.monotonic()-at>=queue.lease_seconds/3:
            lease=queue.renew(lease)
            at=time.monotonic()
    try:
        result=execute(node,lease.template,lease.params,heartbeat=heartbeat,**options)
        queue.complete(lease,result)
        return dict(job=lease.job_id,result=result)
    except StaleLease:raise
    except Exception as exc:
        queue.abandon(lease,retry=False,reason=type(exc).__name__)
        raise
