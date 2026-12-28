"""Private, read-only monthly snapshots from an isolated campaign profile."""
from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile, BadZipFile

from . import program, runner


def filename(month):
    if type(month) is not int or not 1 <= month <= 240:
        raise ValueError('Invalid campaign month')
    return 'autosave_' + program.date(30*month) + '.sav'


def validate(blob, name):
    """A rotating slot is accepted only after both inner dates and CRCs agree."""
    with ZipFile(BytesIO(blob)) as z:
        if sorted(z.namelist()) != ['gamestate', 'meta']:
            raise ValueError('Unexpected save layout')
        for key in ('gamestate', 'meta'):
            # Keep only the header but reach EOF for the complete ZIP CRC.
            with z.open(key) as src:
                header=src.read(4096)
                while src.read(512*1024):
                    pass
            match = re.search(rb'^date="([0-9.]+)"\r?$', header, re.M)
            if (not match or b'v4.6.2"' not in header[:80] or
                    name != 'autosave_'+match[1].decode('ascii')+'.sav'):
                raise ValueError('Wrong internal save date or build')


class BackgroundPoll:
    """One in-flight scan. A final synchronous scan still checks all expected names."""
    def __init__(self, poll):
        self.poll=poll
        self.pending=None

    def __enter__(self):
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='monthly-snapshot')
        return self

    def __call__(self):
        if self.pending is not None:
            if not self.pending.done():
                return False
            previous,self.pending=self.pending,None
            previous.result()
        self.pending=self.pool.submit(self.poll)
        return True

    def __exit__(self,*exc):
        self.pool.shutdown(wait=True)
        if self.pending is not None:
            self.pending.result()


class Capture:
    """Run as a journal heartbeat. Never mutate game-managed autosaves."""
    def __init__(self, profile, months=120):
        if months not in (120,240):
            raise ValueError('Unexpected duration')
        self.profile = Path(profile)
        self.folder = self.profile/'monthly'
        self.expected = {filename(i) for i in range(1,months+1)}
        self.copied = {}

    def poll(self):
        self.folder.mkdir(exist_ok=True)
        runner.local(self.folder, directory=True)
        for path in (self.profile/'save games/lab').glob('autosave_*.sav'):
            name = path.name
            if name not in self.expected or name in self.copied:
                continue
            try:
                blob = runner.local(path).read_bytes()
                validate(blob, name)
            except (BadZipFile, PermissionError, FileNotFoundError):
                continue  # writer has not yet closed the archive
            with (self.folder/name).open('xb') as f:
                f.write(blob)
            self.copied[name] = sha256(blob).hexdigest()

    def finish(self):
        self.poll()
        if set(self.copied) != self.expected:
            raise ValueError('Missing monthly saves: '+str(sorted(self.expected-self.copied.keys())))
        with (self.folder/'index.json').open('x', encoding='utf8') as stream:
            json.dump(self.copied, stream, sort_keys=True)


def files(profile, plan):
    """Return opening plus all internal-date-checked, sealed snapshots."""
    from .fleets24 import hooks
    if (plan.get('monthly_capture') != 1 or plan['template'] != 'campaign'
            or plan['start'] != 0 or plan['stop'] not in (3600,7200)
            or plan['stop'] != plan['params'].get('months',120)*30):
        raise ValueError('Expected a monthly campaign')
    root = runner.local(profile/'monthly', directory=True)
    index = json.loads(runner.local(root/'index.json').read_bytes())
    months=plan['stop']//30
    if set(index) != {filename(i) for i in range(1,months+1)}:
        raise ValueError('Incomplete capture')
    for name, body in hooks().items():
        file = runner.local(profile/'mod/stellar_steward_observer'/name)
        if file.read_text('utf8') != body.rstrip()+'\n':
            raise ValueError('Fleet hook changed')
    errors = runner.local(profile/'logs/error.log').read_text('utf8', errors='replace')
    if re.search(r'sst_?fleet(?:s24)?[.\d]', errors, re.I):
        raise ValueError('Fleet event error')
    seed = runner.local(profile/'save games/lab/seed.sav')
    if runner.digest(seed) != plan['params']['baseline']:
        raise ValueError('Wrong seed')
    yield seed
    for i in range(1,months+1):
        name = filename(i)
        f = runner.local(root/name)
        data = f.read_bytes()
        if sha256(data).hexdigest() != index[name]:
            raise ValueError('Archive changed')
        validate(data, name)
        yield f
