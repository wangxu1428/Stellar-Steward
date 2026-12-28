"""Check verified two-call downloads, local cursor discipline and GPU binding."""
from pathlib import Path
import base64
import hashlib
import json
import tempfile
import unittest
import zlib
from . import guard32 as g


def enc(b):
    return base64.b64encode(zlib.compress(b)).decode()


class Guard(unittest.TestCase):
    def test_scope(self):
        compile(g.REMOTE,'remote','exec')
        for term in ('create_runtime','create_session','delete_runtime','Popen','kill('):
            self.assertNotIn(term,g.REMOTE)
        with self.assertRaises(ValueError):
            g.accept(None,{'gpu':['NVIDIA L4','24000']},0)

    def test_stream(self):
        header={str(i):{} for i in range(16)}
        header['__metadata__']={'index':'3'}
        h=json.dumps(header).encode()
        data=len(h).to_bytes(8,'little')+h+b'fake'
        digest=hashlib.sha256(data).hexdigest()
        line=b'{"index":1,"parity":0}\n'
        root=Path('work/tmp')
        root.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            d=Path(tmp)
            part=dict(index=3,data=enc(data[:80]),digest=digest,size=len(data),offset=0)
            r=dict(gpu=['A100','40960'],log=enc(line),part=part)
            g.accept(d,r,0)
            self.assertFalse((d/'local.json').exists())
            with self.assertRaises(ValueError):
                g.accept(d,r,len(line))
            r['log']=enc(b'')
            part.update(offset=80,data=enc(data[80:]))
            g.accept(d,r,len(line))
            ck=json.loads((d/'local.json').read_bytes())
            self.assertEqual((d/ck['file']).read_bytes(),data)
            part.update(offset=0,data=enc(data[:80]))
            g.accept(d,r,len(line))
            part.update(offset=80,data=enc(data[80:-1]))
            with self.assertRaises(ValueError):
                g.accept(d,r,len(line))
            self.assertEqual((d/ck['file']).read_bytes(),data)
