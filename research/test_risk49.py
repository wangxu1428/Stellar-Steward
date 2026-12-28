import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import numpy as np
from . import dynamic28 as sim, league49, search49, risk49, replicate49
from .test_dynamic28 import FIT


class Pricing(unittest.TestCase):
    def test_price_zero_and_penalties(self):
        default, stats = search49.train(FIT, 24, 64, 4, 8, .125)
        free, again = search49.train(FIT, 24, 64, 4, 8, .125, outage_cost=0.)
        self.assertEqual(stats, again)
        np.testing.assert_array_equal(default.w, free.w)
        for bad in (True, -1., float('inf'), float('nan')):
            with self.assertRaises(ValueError):
                search49.train(FIT, 24, 8, 1, 4, outage_cost=bad)

    def test_higher_price_can_change_selection(self):
        def row(wins, short):
            return dict(n=1000, success=wins, short=short)
        validation = dict(one=dict(forecast=row(50, 40), fast=row(64, 53), safe=row(60, 20),
                                   sacrifice=row(49, 0)))
        self.assertEqual(replicate49.choose(validation, 0), 'fast')
        self.assertEqual(replicate49.choose(validation, 1.), 'safe')
        self.assertEqual(replicate49.choose(validation, 100.), 'safe')
        self.assertEqual(risk49.select(validation, ['fast','safe'], True), 'safe')
        self.assertEqual(risk49.select(validation, ['fast'], True), 'forecast')
        for bad in (True, -1., float('inf'), float('nan')):
            with self.assertRaises(ValueError):
                replicate49.choose(validation, bad)
        validation['one']['safe']['n'] = 999
        with self.assertRaises(ValueError):
            replicate49.choose(validation, 0.)
        with self.assertRaises(ValueError):
            replicate49.restore('../bad', None, {}, None)

    def test_train_freeze_replicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = root/'case.json'
            env.write_text(json.dumps(dict(fit=FIT, test=dict(FIT, gap=17))), encoding='utf-8')
            orig, risk, repeat = (root/x for x in ('orig', 'risk', 'repeat'))
            league49.run(env, orig, quick=True)
            plan = risk49.run(env, orig, risk, quick=True)
            trial_seeds = {v['seed'] for v in plan['tests'].values()}
            self.assertEqual(len(trial_seeds), 4)
            # Replication must not consult a previous test report.
            for folder in (orig, risk):
                (folder/'report.json').write_bytes(b'not for selection')
            orig_gen = sim.prepare
            def gen(cfg, n, seed, hard):
                self.assertTrue((repeat/'selection.json').exists())
                self.assertNotIn(seed, trial_seeds)
                return orig_gen(cfg, n, seed, hard)
            with mock.patch.object(sim, 'prepare', gen):
                rerun = replicate49.run(env, orig, risk, repeat, quick=True)
            self.assertFalse(rerun['live_approved'])
            self.assertEqual(len(rerun['totals']), 4)
            for row in rerun['totals'].values():
                priced = row['priced']
                self.assertEqual(priced['n'], 512)
                diff = priced['outage_vs_frozen']
                self.assertEqual(priced['short'] - row['frozen']['short'], diff['added'] - diff['removed'])
            key = next(iter(plan['hashes']))
            (risk/(key+'.json')).write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'checkpoint'):
                replicate49.restore(key, risk, plan, None)
            env.write_bytes(env.read_bytes()+b' ')
            with self.assertRaisesRegex(ValueError, 'incompatible'):
                replicate49.run(env, orig, risk, root/'extra', quick=True)


if __name__ == '__main__':
    unittest.main()
