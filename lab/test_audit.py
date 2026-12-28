"""Synthetic isolated Steam descriptor checks. Never touch the live userdir."""
import os
from pathlib import Path
import tempfile
import unittest

from lab import audit,program
from lab.test_reconcile import metadata, sample


class PairedCalibration(unittest.TestCase):
    def test_late_rate_is_diagnostic_and_stock_gap_is_signed(self):
        a,b,c=sample(),sample(30),sample(60)
        b['resources']['energy'].update(stock=505,net=5,revenue=15)
        c['resources']['energy'].update(stock=210,net=5,revenue=15)
        report=audit.diagnostics(audit.reconcile.reconcile([a,b,c],metadata()))
        self.assertEqual(report['failed'],2)
        self.assertEqual(report['signals'],{'matches_later_rate':1,'unexplained_stock_delta':1})
        self.assertEqual(report['stock_gaps'],[dict(start='2200.02.01',resource='energy',
                                                    closing_net_residual=-300)])

    def compare(self, left, right):
        a=[sample(),sample(30,stock=500+left)]
        b=[sample(),sample(30,stock=500+right)]
        report=audit.reconcile.compare_ab(a,b,metadata(),metadata('B'))
        return audit.paired_calibration(report)

    def test_shared_errors_do_not_certify_predictions(self):
        r=self.compare(100,100)
        self.assertTrue(r['difference_ok'])
        self.assertFalse(r['predictions_ok'])
        self.assertEqual(r['masked_rows'],14)
        self.assertEqual(r['failed_by_run'],[14,14])
        self.assertEqual(r['first_masked']['start'],'2200.01.01')

    def test_different_error_and_clean_pair(self):
        r=self.compare(0,100)
        self.assertFalse(r['difference_ok'])
        self.assertFalse(r['predictions_ok'])
        self.assertEqual(r['failed_by_run'],[0,14])
        self.assertEqual(r['masked_rows'],0)
        self.assertIsNone(r['first_masked'])
        r=self.compare(0,0)
        self.assertTrue(r['predictions_ok'] and r['difference_ok'])

    def test_short_interval_cannot_pass(self):
        a=[sample(15),sample(30)]
        report=audit.reconcile.compare_ab(a,a,metadata(),metadata('B'))
        r=audit.paired_calibration(report)
        self.assertFalse(r['difference_ok'] or r['predictions_ok'])


class LoadPolicy(unittest.TestCase):
    def setUp(self):
        parent=Path(__file__).resolve().parents[1]/'work/tmp'
        parent.mkdir(exist_ok=True,parents=True)
        tmp=tempfile.TemporaryDirectory(dir=parent,prefix='load-')
        self.addCleanup(tmp.cleanup)
        self.p=Path(tmp.name)
        self.mods=self.p/'mod'
        self.mods.mkdir()
        self.load=self.p/'dlc_load.json'
        self.load.write_bytes(b'{"disabled_dlcs": [], "enabled_mods": ["mod/stellar_steward_observer.mod"]}\n')
        self.main=self.mods/'stellar_steward_observer.mod'
        self.main.write_text('name="lab"')
        self.script=self.mods/'observer/events/a.txt'
        self.script.parent.mkdir(parents=True)
        self.script.write_text('test')
        self.plan=dict(template='steady',params=dict(controller='sprint'),
                       profile_hash=program.fingerprint(self.mods))
        self.extra=self.mods/'ugc_123.mod'
        self.body=b'name="unrelated"\ntags=\n{\n  "test"\n}\nremote_file_id="123"\n'
        self.extra.write_bytes(self.body)

    def verify(self):
        return audit._verify_mods(self.p,self.plan)

    def test_inactive_descriptor_only(self):
        self.assertNotEqual(program.fingerprint(self.mods),self.plan['profile_hash'])
        self.assertEqual(self.verify(),1)
        (self.mods/'ugc_321.mod').write_bytes(self.body.replace(b'123',b'321'))
        self.assertEqual(self.verify(),2)
        self.assertEqual(self.extra.read_bytes(),self.body)
        for file in (self.script,self.main):
            original=file.read_bytes()
            file.write_bytes(original+b' ')
            self.assertRaises(ValueError,self.verify)
            file.write_bytes(original)

    def test_changed_load_never_accepted(self):
        data=self.load.read_bytes()
        for altered in (data.replace(b'.mod"',b'.mod", "mod/ugc_123.mod"'),
                        data.replace(b'[]',b'["disabled"]'),data.replace(b'{',b'{"enabled_mods":[],'),
                        data.replace(b'.mod"',b'.MOD"'),data+b' '):
            self.load.write_bytes(altered)
            self.assertRaises(ValueError,self.verify)
        self.extra.unlink()
        self.assertRaises(ValueError,self.verify)

    def test_not_workshop(self):
        for body in (b'',b'# remote_file_id="123"',b'remote_file_id="321"',
                     self.body*2,self.body+b'remote_file_id=5',b'{\nremote_file_id="123"\n}'):
            self.extra.write_bytes(body)
            self.assertRaises(ValueError,self.verify)
        self.extra.unlink()
        for target in (self.mods/'ugc_123.bad',self.mods/'ugc_name.mod',
                       self.mods/'UGC_123.mod',self.mods/'misc.txt',
                       self.script.parent/'ugc_123.mod'):
            target.write_bytes(self.body)
            self.assertRaises(ValueError,self.verify)
            target.unlink()
        self.extra.mkdir()
        self.assertRaises(ValueError,self.verify)

    def test_not_a_link(self):
        target=self.p/'outside'
        self.extra.rename(target)
        os.link(target,self.extra)
        self.assertRaises(ValueError,self.verify)
        self.extra.unlink()
        try:
            self.extra.symlink_to(target)
        except OSError:
            self.skipTest('Symlink creation unavailable')
        self.assertRaises(ValueError,self.verify)
