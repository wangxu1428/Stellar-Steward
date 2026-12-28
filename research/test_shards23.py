import unittest
from unittest.mock import patch
import numpy as np

from . import shards23 as s
from .test_linked22 import fixture


def example():
    rows = []
    for month in range(3):
        for group, name in enumerate(s.ARMS):
            x = fixture(group+1)
            x['stock'] += 1234 * month
            x['buy'] += 100 * group
            if group == month:
                x['yard'][:, 0] = 0
            for cid in range(group+1):
                rows.append(((name, month, cid), {k: a[cid] for k, a in x.items()}))
    return rows


class ShardTests(unittest.TestCase):
    def test_groups_and_publication(self):
        frames = s.panels(reversed(example()), 3)
        reference = s.run(frames, 'serial', verify=True)
        self.assertEqual(reference.shape, (3, 6, 13))
        for mode in s.MODES[1:]:
            np.testing.assert_array_equal(s.run(frames, mode, verify=True), reference)
        rows = example()
        for (arm, _, _), x in rows:
            if arm == 'native':
                x['stock'][:] = 0
                x['net'][:] = -1000000
        changed = s.run(s.panels(rows, 3), 'batch', verify=True)
        np.testing.assert_array_equal(changed[:, 1:], reference[:, 1:])
        self.assertFalse(np.array_equal(changed[:, 0], reference[:, 0]))

    def test_invalid_panels(self):
        rows = example()
        for invalid in (rows[1:], rows[:-1], rows + [rows[0]]):
            self.assertRaises(ValueError, s.panels, invalid, 3)
        frames = s.panels(rows, 3)
        frames[-1][-1][1]['sites'] = np.full((3, 2), 9, dtype=np.int64)
        for mode in s.MODES:
            self.assertRaises(ValueError, s.run, frames, mode)

    def test_oracle_detects_intermediate_corruption(self):
        advance = s._advance

        def wrong(*args):
            cache = advance(*args)
            cache._state['flow'][0, 0, 0, 0] += 1
            return cache

        with patch.object(s, '_advance', wrong):
            with self.assertRaisesRegex(ArithmeticError, 'flow'):
                s.run(s.panels(example(), 3), 'threads2', verify=True)
