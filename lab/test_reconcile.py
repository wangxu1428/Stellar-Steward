"""Synthetic regressions for monthly observer reconciliation. No game is launched."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import math
import unittest

if __package__:
    from . import observer
    from .reconcile import (ReconcileError,compare_ab,freeze_prediction,
                            reconcile,replay_fixture,validate_snapshots)
else:
    import observer
    from reconcile import (ReconcileError,compare_ab,freeze_prediction,
                           reconcile,replay_fixture,validate_snapshots)


def metadata(run='A',**changes):
    return dict(run_id=run,kind='synthetic',build='4.6.2 (ee11)',seed=17,
                deps={'observer':'test-1'},time='2026-12-27T10:00:00Z')|changes


def sample(day=0,source='pulse',stock=500,net=0):
    year,day_of_year=divmod(day,360)
    month,day_of_month=divmod(day_of_year,30)
    date=f'{2200+year}.{1+month:02d}.{1+day_of_month:02d}'
    return dict(date=date,days_passed=day,source=source,meta=dict(size=110,colonies=3),
                resources={k:dict(stock=stock,net=net,revenue=10+net,expenses=10) for k in observer.RESOURCES},
                prices={k:dict(buy=None,sell=None) for k in observer.MARKET_RESOURCES})


def energy(report,month=0):
    return [r for r in report['rows'] if r['resource']=='energy'][month]


class ReconciliationTests(unittest.TestCase):
    def folder(self):
        base=Path(__file__).resolve().parent.parent/'work'/'tmp'
        base.mkdir(parents=True,exist_ok=True)
        temp=TemporaryDirectory(prefix='stock-diff-',dir=base)
        self.addCleanup(temp.cleanup)
        return Path(temp.name)

    def test_observer_compatibility_and_calendar_rollover(self):
        lines=[]
        for day in (330,360,390):
            s=sample(day)
            rows=['BEGIN|'+s['date'],f'CAL|12.50|{day}','META|110.5|3']
            rows.extend(f'R|{r}|{day}|30|35|5' for r in observer.RESOURCES)
            rows.extend(f'P|{r}|NA|NA' for r in observer.MARKET_RESOURCES)
            lines.extend('SSTOBS|1|A|pulse|'+row for row in rows+['END'])
        frames=observer.parse_log('\n'.join(lines),'A')
        report=reconcile(frames,metadata())
        self.assertEqual((report['compared'],report['failed'],report['months']),(28,0,2))
        self.assertEqual(energy(report)['end'],'2201.01.01')
        self.assertEqual(report['metadata'],metadata())
        self.assertEqual(report['kind'],'synthetic')
        self.assertTrue(report['ok'])
        self.assertEqual(json.loads(json.dumps(report,allow_nan=False)),report)

    def test_initial_short_window_never_scores(self):
        series=[sample(4,source='start',stock=2),sample(30),sample(60)]
        r=reconcile(series,metadata())
        self.assertEqual(r['short'][0]['days'],26)
        self.assertEqual(r['short'][0]['stock_changes'][0]['food'],498)
        self.assertTrue(r['ok'])
        self.assertEqual(r['compared'],14)
        only=reconcile(series[:2],metadata())
        self.assertFalse(only['ok'])
        self.assertEqual((only['compared'],only['failed']),(0,0))
        for frames in ([],series[:1]):
            with self.assertRaises(ReconcileError):reconcile(frames,metadata())

    def test_future_net_cannot_win_and_months_cannot_cancel(self):
        series=[sample(0),sample(30),sample(60)]
        series[0]['resources']['energy'].update(net=2,revenue=12)
        series[1]['resources']['energy'].update(stock=505,net=5,revenue=13)
        series[2]['resources']['energy'].update(stock=507,net=2,revenue=12)
        r=reconcile(series,metadata())
        self.assertEqual(r['failed'],2)
        self.assertEqual([energy(r,i)['residual'] for i in range(2)],[3,-3])
        self.assertEqual(energy(r)['legs'][0]['closing_net_residual'],0)
        self.assertFalse(energy(r)['legs'][0]['ledger']['close']['ok'])
        self.assertEqual(r['ledger_mismatches'],2)
        self.assertEqual(energy(reconcile(series,metadata(),model='ledger'),1)['predicted'],3)
        with self.assertRaises(ReconcileError):reconcile(series,metadata(),model='best_fit')

    def test_frozen_start_and_external_override_integrity(self):
        frames=[sample(0),sample(30),sample(60)]
        overrides={'energy':3}
        frozen=freeze_prediction(frames[0],run_id='A',deltas=overrides)
        overrides['energy']=8
        self.assertEqual(frozen['expected']['energy'],3)
        frames[1]['resources']['energy']['stock']=503
        frames[2]['resources']['energy']['stock']=503
        second=freeze_prediction(frames[1],run_id='A')
        predictions=json.loads(json.dumps([frozen,second]))
        report=reconcile(frames,metadata(),predictions=predictions)
        self.assertTrue(report['ok'])
        self.assertEqual(energy(report)['forecast_seals'],[frozen['seal']])
        for invalid in [[],[frozen],[second,frozen],[None,second],
                        [frozen|{'expected':{}},second],[frozen|{'deltas':{'energy':8}},second],
                        [freeze_prediction(frames[0],run_id='B'),second]]:
            with self.assertRaises(ReconcileError):reconcile(frames,metadata(),predictions=invalid)
        frames[0]['prices']['food']['buy']=1.25
        with self.assertRaises(ReconcileError):reconcile(frames,metadata(),predictions=predictions)

    def test_absolute_and_relative_are_independent(self):
        for actual,predicted,label,ok in [(0,0,'both',True),(0,.05,'absolute_only',True),
                                           (1000,999,'relative_only',True),(-1000,-999,'relative_only',True),
                                           (1000,998,'outside',False),(-2,2,'outside',False)]:
            a,b=sample(0,stock=1500),sample(30,stock=1500)
            a['resources']['energy']['net']=predicted
            b['resources']['energy']['stock']+=actual
            r=reconcile([a,b],metadata())
            self.assertEqual((energy(r)['classification'],r['ok']),(label,ok))

    def test_ledger_diagnostic_does_not_change_prediction(self):
        a,b=sample(0),sample(30)
        a['resources']['energy'].update(revenue=3,expenses=4.5)
        r=reconcile([a,b],metadata())
        self.assertEqual(r['ledger_mismatches'],1)
        self.assertTrue(r['ok'])
        self.assertFalse(reconcile([a,b],metadata(),model='ledger')['ok'])

    def test_missing_and_misaligned_rows_are_rejected(self):
        a,b,c=sample(0),sample(30),sample(60)
        for frames in [[a,a],[a,c],[b,a],[a,b,sample(44)],[a,b,sample(60,'manual')],
                       [a,b|{'date':'2200.01.01'}],[a,b|{'date':'2200.02.31'}],
                       [a,b|{'days_passed':1}],[a,b|{'source':'start'}],[a,b|{'prices':{}}],
                       [a,b|{'run_id':'A'}],[a|{'run_id':'A'},b|{'run_id':'B'}],
                       [a,b|{'meta':{'size':-10,'colonies':1}}]]:
            with self.assertRaises(ReconcileError):reconcile(frames,metadata())
        for field in ('stock','net','revenue','expenses'):
            invalid=deepcopy(b)
            del invalid['resources']['sr_zro'][field]
            with self.assertRaises(ReconcileError):validate_snapshots([a,invalid])
        tagged=[a|{'run_id':'A'},b|{'run_id':'A'}]
        self.assertEqual(len(validate_snapshots(tagged)),2)
        with self.assertRaises(ReconcileError):validate_snapshots(tagged,'B')

    def test_bad_numbers_and_bad_metadata(self):
        a,b=sample(),sample(30)
        for value in (math.nan,math.inf,-math.inf,True,'1',None):
            x=deepcopy(a)
            x['resources']['trade']['net']=value
            with self.assertRaises(ReconcileError):reconcile([x,b],metadata())
            with self.assertRaises(ReconcileError):freeze_prediction(a,run_id='A',deltas={'food':value})
            with self.assertRaises(ReconcileError):reconcile([a,b],metadata(),abs_tol=value)
        for value in (-1,1,math.nan,math.inf):
            with self.assertRaises(ReconcileError):reconcile([a,b],metadata(),rel_tol=value)
        for meta in ({},metadata(kind='unknown'),metadata(build=''),metadata(time='not-a-date'),
                     metadata(deps={'test':math.nan}),metadata(seed=math.nan)):
            with self.assertRaises(ReconcileError):reconcile([a,b],meta)
        with self.assertRaises(ReconcileError):reconcile([sample(0,stock=-1e308),sample(30,stock=1e308)],metadata())

    def test_paired_runs_cancel_only_common_drift(self):
        a=[sample(),sample(30,stock=507)]
        b=[sample(stock=20),sample(30,stock=27)]
        self.assertEqual(reconcile(a,metadata())['failed'],14)
        self.assertEqual(compare_ab(a,b,metadata(),metadata('B'))['failed'],0)
        b[1]['resources']['energy']['stock']=29
        report=compare_ab(a,b,metadata(),metadata('B'),fixture_dir=self.folder())
        self.assertEqual(report['failed'],1)
        self.assertEqual(energy(report)['actual'],2)
        expected=[freeze_prediction(b[0],run_id='B',deltas={'energy':2})]
        self.assertTrue(compare_ab(a,b,metadata(),metadata('B'),predictions_b=expected)['ok'])
        for right in [metadata(),metadata('B',kind='game'),metadata('B',build='4.7'),
                      metadata('B',seed=44),metadata('B',deps={})]:
            with self.assertRaises(ReconcileError):compare_ab(a,b,metadata(),right)
        for bad in [None,'unknown','']:
            with self.assertRaises(ReconcileError):
                compare_ab(a,b,metadata(seed=bad),metadata('B',seed=bad))
        with self.assertRaises(ReconcileError):compare_ab(a,[sample(1),sample(31)],metadata(),metadata('B'))

    def test_opening_mismatch_and_naive_run_times_are_not_pairs(self):
        left=[sample(),sample(30)]
        for key,wrong in [('size',111),('colonies',1)]:
            right=deepcopy(left)
            right[0]['meta'][key]=wrong
            with self.assertRaises(ReconcileError):
                compare_ab(left,right,metadata(),metadata('B'))
        for value in ('2026-12-27','2026-12-27T23:00:00'):
            with self.assertRaises(ReconcileError): reconcile(left,metadata(time=value))
        self.assertTrue(reconcile(left,metadata(time='2026-12-27T23:00:00+08:00'))['ok'])

    def test_fixture_deduplication_no_clobber_and_replay(self):
        folder=self.folder()
        a,b=sample(0),sample(30)
        b['resources']['energy']['stock']=510
        meta=metadata('private-run-99',deps={'player':'do-not-publish'},username='personal')
        first=reconcile([a,b],meta,fixture_dir=folder)
        name,=first['fixtures']
        path=folder/name
        content=path.read_bytes()
        for private in (b'private-run-99',b'do-not-publish',b'personal',b'food',b'prices'):
            self.assertNotIn(private,content)
        again=reconcile([a,b],meta|dict(time='2026-12-28T13:00:01Z',run_id='new-run'),fixture_dir=folder)
        self.assertEqual(again['fixtures'],[name])
        self.assertEqual(path.read_bytes(),content)
        replay=replay_fixture(path)
        self.assertTrue(replay['reproduced'])
        self.assertEqual(replay['row']['residual'],10)
        game=reconcile([a,b],meta|dict(kind='game'),fixture_dir=folder)
        self.assertNotEqual(game['fixtures'],[name])
        self.assertEqual(len(list(folder.iterdir())),2)
        changed=content.replace(b'"stock":510',b'"stock":511')
        self.assertNotEqual(changed,content)
        path.write_bytes(changed)
        with self.assertRaises(ReconcileError):replay_fixture(path)
        with self.assertRaises(ReconcileError):reconcile([a,b],meta,fixture_dir=folder)
        self.assertEqual(path.read_bytes(),changed)

    def test_paired_fixture_replays_two_legs(self):
        folder=self.folder()
        a,b=sample(),sample(30)
        b['resources']['trade']['stock']=530
        report=compare_ab([a,a|dict(date=b['date'],days_passed=30)],[a,b],
                          metadata(),metadata('B'),fixture_dir=folder)
        replay=replay_fixture(folder/report['fixtures'][0])
        self.assertEqual((replay['row']['actual'],len(replay['row']['legs'])),(30,2))
        self.assertTrue(replay['reproduced'])


if __name__=='__main__':
    unittest.main()
