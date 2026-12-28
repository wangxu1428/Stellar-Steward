import unittest

import numpy as np

from research.ships17 import DOMAIN, FEATURE_NAMES, NAMES, sample


class Ships17Test(unittest.TestCase):
    def test_contract_reproducibility_and_feasible_baseline(self):
        a = sample(np, 256, 2718)
        b = sample(np, 256, 2718)
        self.assertEqual(DOMAIN, 'ships')
        self.assertEqual(a[0].shape, (256, len(FEATURE_NAMES)))
        self.assertEqual(a[1].shape, (256, len(NAMES)))
        self.assertEqual(a[2].shape, (256,))
        for x, y in zip(a, b):
            np.testing.assert_array_equal(x, y)
        rows = np.arange(len(a[2]))
        self.assertTrue(np.all(np.isfinite(a[1][rows, a[2]])))
        self.assertFalse(np.isnan(a[1]).any())
        self.assertTrue(np.all(np.isfinite(a[0])))

    def test_shift_and_large_batch(self):
        ordinary = sample(np, 65536, 19)
        shifted = sample(np, 1024, 19, shift=True)
        self.assertEqual(ordinary[0].dtype, np.float32)
        self.assertEqual(ordinary[1].dtype, np.float32)
        self.assertEqual(ordinary[2].dtype, np.int32)
        self.assertFalse(np.array_equal(ordinary[0][:1024], shifted[0]))
        idx = np.arange(len(ordinary[2]))
        self.assertTrue(np.all(np.isfinite(ordinary[1][idx, ordinary[2]])))
        self.assertFalse(np.isnan(ordinary[1]).any())

    def test_single_row_boundaries(self):
        for seed in (0, 2**31 - 1):
            f, v, base = sample(np, 1, seed, shift=True)
            self.assertEqual(f.shape, (1, len(FEATURE_NAMES)))
            self.assertGreaterEqual(base[0], 0)
            self.assertLess(base[0], len(NAMES))
            self.assertTrue(np.isfinite(v[0, base[0]]))


if __name__ == '__main__':
    unittest.main()
