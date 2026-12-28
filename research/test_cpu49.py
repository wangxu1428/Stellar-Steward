import os
import tempfile
import unittest

import numpy as np

from . import cpu49
from . import dynamic28 as d


FIT = dict(offers={'0': 1, '1': 2, '11': 1}, changes=4, war_span=[35],
           gross_use=45, gap=60, alloy=28, science=126)


class TestCPU49(unittest.TestCase):
    def test_sizes_repeatability_and_roundtrip(self):
        for n in (1, 7):
            case = d.prepare(FIT, n, 19)
            policy, stats = cpu49.fit(case, 73)
            again, stats_again = cpu49.fit(case, 73)
            view = d.see(case[0], case[1], 0, case[2][0])
            np.testing.assert_array_equal(policy(view), again(view))
            final, _ = d.play(case, policy)
            self.assertEqual(final.alloy.shape, (n,))
            self.assertEqual(stats, stats_again)
            with tempfile.TemporaryDirectory() as directory:
                path = os.path.join(directory, 'policy.npz')
                policy.save(path)
                restored = cpu49.Policy.load(path)
                np.testing.assert_array_equal(policy(view), restored(view))

    def test_rejects_invalid_weights(self):
        with self.assertRaises(ValueError):
            cpu49.Policy(np.zeros((24, 3)))
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'bad.npz')
            with open(path, 'wb') as f:
                np.savez(f, version=np.array([1]), weights=np.full((24, 4), np.nan))
            with self.assertRaises(ValueError):
                cpu49.Policy.load(path)


if __name__ == '__main__':
    unittest.main()
