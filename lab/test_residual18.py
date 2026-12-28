"""Offline attribution and privacy regressions using only synthetic budgets."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from . import drift17, forecast18, reconcile, residual18
from .test_reconcile import sample


def synthetic():
    panels={}
    frozen=[]
    for j,key in enumerate(('secret_player','secret_other')):
        rows=[]
        stock=1000
        for i in range(14):
            # Two countries share dates but never histories. In the held-out
            # month one trend continues and the other flattens.
            if i:
                stock+=i if not j or i!=13 else 12
            frame=sample(30*i,source='pulse' if i else 'manual')
            frame['resources']['energy'].update(stock=stock,revenue=20+i,expenses=20,net=i)
            rows.append(frame)
            if i<13:
                base=reconcile.freeze_prediction(frame,run_id=key)
                frozen.append(dict(forecast=drift17.forecast(rows,base),
                                   trend=forecast18.forecast(rows,base),
                                   late=bool(j and i==12)))
        panels[key]=({'player':not j},rows)
    return panels,frozen


class ResidualTests(unittest.TestCase):
    def test_holdout_uses_interval_opening_and_separates_late_rows(self):
        report,countries,resources,examples=residual18.compare(*synthetic())
        self.assertEqual(report['totals']['first_year']['compared'],12*2*14)
        tail=report['totals']['after_year_one']
        self.assertEqual(tail['compared'],28)
        self.assertEqual(tail['late'],14)
        self.assertEqual(tail['trend18_vs_opening_fixed'],1)
        self.assertEqual(tail['trend18_vs_opening_regressed'],1)
        self.assertEqual(tail['trend18_vs_opening_still_failed'],0)
        self.assertEqual(tail['trend18_absolute'],1)
        self.assertEqual(tail['trend18_failed'],1)
        self.assertTrue(examples)
        self.assertEqual(len(countries),2*3)
        self.assertEqual(len(resources),14*3)
        self.assertEqual(sum(c['compared'] for c in report['delivery']
                             if c['phase']=='after_year_one'),28)

    def test_seals_dates_and_late_flags_are_checked(self):
        panel,records=synthetic()
        for field in ('forecast','trend'):
            other=deepcopy(records)
            other[2][field]['expected']['food']+=1
            with self.assertRaises(ValueError):
                residual18.compare(panel,other)
        for bad in (records[:-1],records+[records[0]],list(reversed(records)),
                    [dict(records[0],late=1),*records[1:]]):
            with self.assertRaises(ValueError):
                residual18.compare(panel,bad)
        old=[dict(forecast=r['forecast'],late=r['late']) for r in records]
        with self.assertRaises(ValueError):
            residual18.compare(panel,old)
        report,*_=residual18.compare(panel,old,recorded=False)
        self.assertFalse(report['recorded_trend'])

    def test_archive_replay_no_names_and_tampering(self):
        parent=Path(__file__).resolve().parents[1]/'work/tmp'
        parent.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(dir=parent,prefix='residual18-') as d:
            dest=Path(d)/'output'
            report=residual18._write(dest,*residual18.compare(*synthetic()))
            path=dest/'examples.jsonl'
            for f in dest.iterdir():
                self.assertNotIn(b'secret_',f.read_bytes())
            args=report['examples']
            self.assertGreater(args['count'],0)
            self.assertEqual(residual18.replay_examples(path,**args),args['count'])
            first=json.loads(path.read_text('utf8').splitlines()[0])
            self.assertEqual(set(first['case']),{'actual','resource','history'})
            path.write_bytes(path.read_bytes()[:-10])
            with self.assertRaises(ValueError):
                residual18.replay_examples(path,**args)
            with self.assertRaises(FileExistsError):
                residual18._write(dest,*residual18.compare(*synthetic()))
