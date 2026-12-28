from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
from . import dynamic28 as d, tools32 as e, audit49
from .test_dynamic28 import FIT


def fixture(index, hard, dest=None):
    seed = 94000000 + 2*index + int(hard)
    case = d.prepare(FIT, 18, seed, hard)
    end, history = d.play(case, d.balance, True)
    commands = np.stack([2*np.searchsorted(e.BITS, d.pick(v, a)) + a % 2 for v, a in history])
    results = e.grade(case)
    union = np.logical_or.reduce([d.score(s) for s in results.values()])
    won = d.score(end)
    pre = d.score(results["reactive"])
    essential, _ = e.ablate(case, commands, won)
    if dest:
        name = "test" if hard else "fit"
        np.savez(dest/f"blind-{index}-{name}.npz", actions=commands, base=pre, trained=won,
                 rule_union=union, pairs=essential)
    return dict(seed=seed, hard=hard, base=e.record(results["reactive"]),
                trained=dict(model=e.record(end), rules={k:e.record(s) for k, s in results.items()},
                             unique=0, missed=int((union & ~won).sum())),
                gains=int((won & ~pre).sum()), losses=int((pre & ~won).sum()), unique=0, essential=0)


class AuditTests(unittest.TestCase):
    def test_blind_splits_and_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            r = dict(fit=fixture(3, False, path), test=fixture(3, True, path))
            check = audit49.replay(dict(fit=FIT, test=FIT), r, 3, path)
            self.assertEqual(check["test"]["replayed"], 18)
            self.assertRaises(ValueError, audit49.replay, dict(fit=FIT, test=FIT), r, 4, path)
            file = path/"blind-3-test.npz"
            with np.load(file, allow_pickle=False) as z:
                changed = dict(z)
            changed["trained"][0] ^= True
            np.savez(file, **changed)
            self.assertRaises(ValueError, audit49.replay, dict(fit=FIT, test=FIT), r, 3, path)

    def test_count_checks_and_seed_reuse(self):
        r = dict(fit=fixture(1, False), test=fixture(1, True))
        line = json.dumps(dict(index=1, blind=r)) + '\n'
        result = audit49.summarize(StringIO(line))
        self.assertEqual(result["totals"]["fit"]["n"], 18)
        self.assertRaises(ValueError, audit49.summarize, StringIO(line + line))
        self.assertRaises(ValueError, audit49.summarize,
                          StringIO(line + json.dumps(dict(index=2, blind=r))))
        self.assertRaises(ValueError, audit49.summarize, StringIO('{}'))
        bad = dict(r["fit"], unique=True)
        self.assertRaises(ValueError, audit49.audit_row, bad)
        self.assertRaises(ValueError, audit49.audit_row, dict(r["test"], gains=9999))
        self.assertRaises(ValueError, audit49.audit_row, dict(r["fit"], essential=1))
