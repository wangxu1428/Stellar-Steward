import unittest

import numpy as np

from research.pop17 import DOMAIN, FEATURE_NAMES, NAMES, sample


class Pop17Tests(unittest.TestCase):
    def test_reproducible_and_valid(self):
        a = sample(np, 2048, 731)
        b = sample(np, 2048, 731)
        for x, y in zip(a, b):
            np.testing.assert_array_equal(x, y)
        features, values, baseline = a
        self.assertEqual(DOMAIN, 'pop')
        self.assertEqual(features.shape, (2048, len(FEATURE_NAMES)))
        self.assertEqual(values.shape, (2048, len(NAMES)))
        self.assertEqual(values.dtype, np.float32)
        self.assertEqual(baseline.dtype, np.int32)
        self.assertTrue(np.all(np.isfinite(values) | np.isneginf(values)))
        self.assertTrue(np.all(np.isfinite(values[np.arange(len(baseline)), baseline])))

    def test_shift_and_edges(self):
        f0, v0, b0 = sample(np, 4096, 12)
        f1, v1, b1 = sample(np, 4096, 12, shift=True)
        self.assertFalse(np.array_equal(f0, f1))
        self.assertTrue(np.all(np.isfinite(v1) | np.isneginf(v1)))
        self.assertTrue(np.all(np.isfinite(v1[np.arange(len(b1)), b1])))
        self.assertTrue(np.all(np.any(np.isfinite(v1), axis=1)))
        self.assertTrue(np.all(np.any(np.isfinite(v0), axis=1)))


if __name__ == '__main__':
    unittest.main()
