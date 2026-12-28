import json
from pathlib import Path
import tempfile
import unittest

from research.intake34 import inspect


class TestIntake(unittest.TestCase):
    def setUp(self):
        tmp=Path('work/tmp')
        tmp.mkdir(parents=True,exist_ok=True)
        ctx=tempfile.TemporaryDirectory(dir=tmp)
        self.addCleanup(ctx.cleanup)
        self.root=Path(ctx.name)
        self.a=dict(step_id='1',date='2200.02.30',outcome_date='2200.03.01',
                    locator='1',outcome_locator='2',before_save='1.sav',after_save='2.sav',
                    observed={'stocks':{'food':0}},after={'stocks':{'food':3}},
                    execution='observed',options=['a','b'],chosen='a',options_source='visible',
                    options_complete=True,decision_type='trade',atomic=True,outcome_leak_checked=True)
        self.game=dict(game_id='a',lineage_id='b',version='4.6.2',source_kind='save',steps=[self.a])
        for name in ['1.sav','2.sav']:
            (self.root/name).write_text(name)

    def check(self):
        (self.root/'game.json').write_text(json.dumps(self.game),encoding='utf-8')
        return inspect(self.root)

    def test_candidate_only(self):
        r=self.check()
        self.assertEqual((r['candidates'],r['admitted']),(1,0))

    def test_reject(self):
        for patch,reason in [
            ({'date':None},'date'),({'chosen':'c'},'choices'),
            ({'observed':{'stocks':{'food':None}}},'before'),
            ({'after_save':'../1.sav'},'after_evidence'),
            ({'after_save':'1.sav'},'reused_evidence'),
            ({'after':{'food':None}},'after'),({'atomic':False},'atomic'),
            ({'options_source':'reported'},'menu_unverified'),
            ({'outcome_leak_checked':False},'leak_review')]:
            with self.subTest(reason=reason):
                self.game['steps']=[dict(self.a,**patch)]
                r=self.check()
                self.assertEqual(r['candidates'],0)
                self.assertIn(reason,r['issues'])

    def test_split(self):
        self.game['source_url']='https://example.org/video'
        self.check()
        (self.root/'b').mkdir()
        (self.root/'b/game.json').write_text(json.dumps(dict(self.game,game_id='c',lineage_id='d')))
        with self.assertRaisesRegex(ValueError,'crosses'):
            inspect(self.root)
