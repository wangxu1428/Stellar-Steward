import tempfile
import unittest
from pathlib import Path
import numpy as np
from . import dynamic28 as sim, search49 as search
from .test_dynamic28 import FIT


class SearchTests(unittest.TestCase):
    def test_shared_vs_independent(self):
        candidates = np.stack((search.START, search.LOW, search.HIGH))
        for gap in (7, 22, 60):
            case = sim.prepare(dict(FIT, gap=gap), 21, 100+gap, True)
            s, t, _ = search.shared(case, len(candidates))
            self.assertTrue(np.shares_memory(t.menus, case[1].menus))
            self.assertTrue(np.shares_memory(s.reserve, case[0].reserve))
            self.assertFalse(t.menus.flags.writeable)
            self.assertFalse(s.reserve.flags.writeable)
            batched = search.evaluate_population(case, candidates, gap)
            for i, w in enumerate(candidates):
                expected, _ = sim.play(case, search.Policy(w, gap))
                for x, y in zip(expected, batched, strict=True):
                    np.testing.assert_array_equal(x, y[i], strict=True)

    def test_snapshot_and_legality(self):
        model, stats = search.train(FIT, 310, 32, 2, 8)
        again, _ = search.train(FIT, 310, 32, 2, 8)
        np.testing.assert_array_equal(model.w, again.w)
        self.assertEqual(stats["episodes"], 1024)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'candidate.json'
            model.save(path)
            self.assertRaises(FileExistsError, model.save, path)
            restored = search.Policy.load(path)
            case = sim.prepare(FIT, 128, 491)
            state, _ = sim.play(case, model)
            other, history = sim.play(case, restored, True)
            for x, y in zip(state, other, strict=True):
                np.testing.assert_array_equal(x, y, strict=True)
            for view, orders in history:
                self.assertTrue(((orders >= 0) & (orders < 4)).all())
                self.assertFalse((sim.pick(view, orders) & ~view.cards).any())
        self.assertRaises(ValueError, search.Policy, np.full(len(search.START), np.nan), 22)
        self.assertRaises(ValueError, search.Policy, search.START, 0)

    def test_no_peeking(self):
        case = sim.prepare(FIT, 50, 712)
        s, tape, _ = case
        visible = sim.see(s, tape, 0, 0)
        policy = search.Policy(search.START, FIT['gap'])
        wanted = policy(visible)
        tape.menus[1:] = 31
        tape.onset[:] = 2
        tape.demand[:] = 95
        np.testing.assert_array_equal(wanted, policy(sim.see(s, tape, 0, 0)))
