import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import numpy as np

from . import ablate49, bench49, compile49, demo49, league49, search49
from . import dynamic28 as sim
from .test_dynamic28 import FIT


class League(unittest.TestCase):
    def test_public_demo(self):
        a = demo49.run()
        self.assertFalse(a['live_approved'])
        self.assertEqual({k:(v['success'], v['short']) for k,v in a['results'].items()},
                         {'推演规则':(178,134), '初版搜索':(218,152), '稳供定价':(224,126)})
        self.assertEqual(a, demo49.run())
        with self.assertRaises(ValueError):
            demo49.run(n=1, row=1)

    def test_validation(self):
        for bad in (dict(offers={}), dict(offers={'32': 4}), dict(offers={'0': False, '1': 4}),
                    dict(offers={'0': 4.0}), dict(changes=4.0), dict(gap=float("nan")),
                    dict(gap=22.1), dict(gross_use=-1), dict(war_span=[]), dict(war_span=[None]),
                    dict(science=True), dict(alloy=float('inf'))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                league49.scenario(dict(FIT, **bad))
        self.assertEqual(league49.scenario(dict(FIT, gap=22.0)), FIT)

    def test_quick_holdout_and_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root/'case.json'
            out = root/'new'
            src.write_text(json.dumps(dict(fit=FIT, test=dict(FIT, gap=17))), encoding='utf-8')
            gen, traces = sim.prepare, []
            def check(cfg, n, seed, *args):
                traces.append((seed, (out/'selection.json').exists(), cfg['gap']))
                return gen(cfg, n, seed, *args)
            with mock.patch.object(sim, 'prepare', check):
                result = league49.run(src, out, quick=True)
            self.assertFalse(result['live_approved'])
            self.assertEqual(len(traces), sum(not frozen for _, frozen, _ in traces) + 4)
            self.assertTrue(all(frozen for _, frozen, _ in traces[-4:]))
            self.assertTrue(all(gap == FIT['gap'] for _, _, gap in traces[:-2]))
            self.assertTrue(set(x[0] for x in traces[-4:]).isdisjoint(x[0] for x in traces[:-4]))
            with self.assertRaises(FileExistsError):
                league49.run(src, out, quick=True)
            for split in result['tests'].values():
                row = split['scores'][result['selected']]
                rule = split['scores'][split['strongest_rule']]
                self.assertEqual(row['only'] - row['lost'], row['success'] - rule['success'])
            self.assertEqual(ablate49.run(src, out, 64)['frozen'], result['selected'])
            src.write_bytes(src.read_bytes()+b' ')
            with self.assertRaises(ValueError):
                ablate49.run(src, out, 64)
            for key in ('linear-490001', 'search-490001', 'replay-490001'):
                model = ablate49.load_model(out, key)
                self.assertTrue(callable(model))
                path = out/(key+('.npz' if key.startswith('linear') else '.json'))
                path.write_bytes(path.read_bytes()+b' ')
                with self.assertRaisesRegex(ValueError, 'checkpoint'):
                    ablate49.load_model(out, key)
            with self.assertRaises(ValueError):
                ablate49.load_model(out, '../search-490001')

    def test_intervene(self):
        case = sim.prepare(FIT, 32, 400)
        first = sim.see(case[0], case[1], 0, 0)
        for select in (1, 2, 3):
            policy = ablate49.intervention(lambda v: v.cards*0+3, lambda v: v.cards*0, select)
            np.testing.assert_array_equal(policy(first), select)
            np.testing.assert_array_equal(policy(first._replace(left=218)), 0)
        with self.assertRaises(ValueError):
            ablate49.intervention(None, None, 4)
        row = ablate49.check(case, sim.forecast, sim.forecast)
        self.assertTrue(all(v['only'] == v['lost'] == 0 for v in row['effects'].values()))


class Compiler(unittest.TestCase):
    def test_all_masks_and_extremes(self):
        case = sim.prepare(FIT, 256, 57, True)
        view = sim.see(case[0], case[1], 0, 0)._replace(cards=np.arange(256)%32)
        for weights in (search49.LOW, search49.START, search49.HIGH):
            for window in (1, 12, 22, 60):
                original = search49.Policy(weights, window)
                for sparse in (True, False):
                    compiled = compile49.Compiled(original, sparse=sparse)
                    for rem in (1, 5, 11, 12, 13, 22, 23, 167, 240):
                        for demand in (0, 40):
                            v = view._replace(left=rem, war=np.full_like(view.war, demand))
                            np.testing.assert_array_equal(compiled(v), original(v), strict=True)
                    self.assertFalse(np.shares_memory(compiled.w, original.w))
                    self.assertFalse(compiled.w.flags.writeable)
                    with self.assertRaises(ValueError):
                        compiled(view._replace(left=0))
        with self.assertRaises(TypeError):
            compile49.Compiled(sim.forecast)

    def test_short_windows_sparse_empty_and_population(self):
        for n, gap in ((0, 22), (17, 5), (121, 37), (2, 60)):
            cfg = dict(FIT, gap=gap)
            case = sim.prepare(cfg, n, 18, True)
            model = search49.Policy(search49.START, gap)
            compiled = compile49.Compiled(model)
            for sample in (case, search49.shared(case, 3)):
                ref = sim.play(sample, model)[0]
                got = sim.play(sample, compiled)[0]
                for x, y in zip(ref, got, strict=True):
                    np.testing.assert_array_equal(x, y, strict=True)
        result = bench49.replay(FIT, model, 64, 7, 2, True)
        self.assertTrue(result['matches'])
        self.assertGreater(result['actions'], result['different_offers'])
        mem = bench49.prefix_check()
        self.assertLess(mem['stored_bytes'], mem['full_bytes'])


if __name__ == '__main__':
    unittest.main()
