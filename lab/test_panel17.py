import json
import tempfile
from pathlib import Path
import unittest
from . import panel17,drift17
from .runner import digest
from .test_program import log
from .test_reconcile import metadata


class LivePanelTests(unittest.TestCase):
    def setUp(self):
        parent=Path(__file__).resolve().parents[1]/'work/tmp'
        parent.mkdir(exist_ok=True,parents=True)
        tmp=tempfile.TemporaryDirectory(dir=parent,prefix='panel17-')
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.plan=dict(run_id='test',start=0,stop=60,panel_rule=digest(drift17.__file__),
                       panel=[dict(unique=True,player=flag,colonies=1) for flag in (True,False)])
        self.text='\n'.join(line.replace('SSTOBS|','SSTROW|') for i in range(2)
                            for line in log('test_c'+str(i)).splitlines() if 'SSTOBS|' in line)

    def test_separate_streams_replay_and_late_counter(self):
        live=panel17.LivePanel(self.path,self.plan)
        live.consume(self.text.splitlines())
        primary=panel17.read(self.text,self.plan)['test_c0'][1]
        def check():
            return panel17.evaluate(self.text,self.plan,metadata(),primary,self.path)
        r=check()
        self.assertEqual([(x['late'],x['corrected'],x['compared']) for x in r],[(2,0,28)]*2)
        lines=live.file.read_text().splitlines()
        bad=json.loads(lines[0])
        bad['forecast']['expected']['minerals']+=1
        lines[0]=json.dumps(bad)
        live.file.write_text('\n'.join(lines))
        self.assertRaises(ValueError,check)

    def test_late_must_be_boolean(self):
        live=panel17.LivePanel(self.path,self.plan)
        live.consume(self.text.splitlines())
        primary=panel17.read(self.text,self.plan)['test_c0'][1]
        live.file.write_text(live.file.read_text().replace('"late": true','"late": 999',1))
        self.assertRaises(ValueError,panel17.evaluate,self.text,self.plan,metadata(),primary,self.path)

    def test_absent_or_mixed_countries_rejected(self):
        one=self.text.split('SSTROW|1|test_c1')[0]
        self.assertRaises(ValueError,panel17.read,one,self.plan)
        self.assertRaises(ValueError,panel17.read,self.text.replace('test_c1','other'),self.plan)
        self.assertRaises(ValueError,panel17.read,self.text+self.text,self.plan)
