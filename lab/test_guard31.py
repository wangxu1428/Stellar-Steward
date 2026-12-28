"""Offline checks. Do not contact any runtime."""
import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
import zlib
from . import guard31 as guard


class Pool:
    def __init__(self,acc='A100'):
        self.acc=acc

    def query(self):
        return [dict(name='runtimes/mock',runtimeSpec=dict(accelerator=self.acc))]


class A100GuardTests(unittest.TestCase):
    def test_pinned(self):
        identity=hashlib.sha256(b'runtimes/mock').hexdigest()
        self.assertEqual(guard.bind(Pool(),identity),'runtimes/mock/sessions/steward31')
        for fingerprint,acc in [('0'*64,'A100'),(identity,'L4')]:
            with self.assertRaises(LookupError):
                guard.bind(Pool(acc),fingerprint)
        with self.assertRaises(ValueError):
            guard.bind(Pool(),identity[:12])

    def test_remote_scope(self):
        window=dict(start=7,deadline=86407)
        uid='steward31_aabbccddeeff'
        code=guard.command(uid,window,0,0,True,False)
        compile(code,'watch','exec')
        for bad in ('Popen','create_runtime','delete_runtime','kill(','create_session'):
            self.assertNotIn(bad,code)
        with self.assertRaises(ValueError):
            guard.command(uid+'/../',window,0,0,False,False)
        with self.assertRaises(ValueError):
            guard.command(uid,dict(start=0,deadline=90000),0,0,False,False)

    def test_checkpoints_and_cursor(self):
        def encode(data):
            return base64.b64encode(zlib.compress(data)).decode()
        def store(data):
            return [hashlib.sha256(data).hexdigest(),encode(data)]
        z=io.BytesIO()
        with zipfile.ZipFile(z,'w') as out:
            out.writestr('state/data.pkl',b'archive')
        h=json.dumps({'tensor':dict(data_offsets=[0,2])}).encode()
        b=len(h).to_bytes(8,'little')+h+b'xx'
        data=b'{"index":1}\n'
        row=dict(gpu=['A100','40960'],offset=len(data),checkpoint=1,history=encode(data),
                 files={'resume.pt':store(z.getvalue()),'best.safetensors':store(b)})
        root=Path('work/tmp')
        root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            folder=Path(tmp)
            guard.receive(folder,row,0)
            first=(folder/'local.json').read_bytes()
            self.assertEqual((folder/'progress.jsonl').read_bytes(),data)
            row.update(checkpoint=2,history=encode(b''))
            row['files']['resume.pt'][0]='invalid'
            with self.assertRaises(ValueError):
                guard.receive(folder,row,len(data))
            self.assertEqual((folder/'local.json').read_bytes(),first)
            row['files']['resume.pt']=store(z.getvalue())
            guard.receive(folder,row,len(data))
            self.assertEqual(json.loads((folder/'local.json').read_bytes())['slot'],1)
            self.assertEqual((folder/'0-best.safetensors').read_bytes(),b)
            duplicate=dict(row,history=encode(data),offset=len(data)*2)
            duplicate.pop('files')
            with self.assertRaises(ValueError):
                guard.receive(folder,duplicate,len(data))
            self.assertEqual((folder/'progress.jsonl').read_bytes(),data)
            row.update(gpu=['A100','81920'])
            with self.assertRaises(LookupError):
                guard.receive(folder,row,len(data))
