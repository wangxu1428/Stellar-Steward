import unittest

import numpy as np

from research import tech17


class Tech17Tests(unittest.TestCase):
    def test_reproducible_shape_and_finite_values(self):
        a = tech17.sample(np, 128, 731)
        b = tech17.sample(np, 128, 731)
        self.assertEqual(a[0].shape, (128, len(tech17.FEATURE_NAMES)))
        self.assertEqual(a[1].shape, (128, len(tech17.NAMES)))
        for x, y in zip(a, b):
            np.testing.assert_array_equal(x, y)
        self.assertFalse(np.isnan(a[1]).any())
        self.assertTrue(np.isfinite(a[0]).all())

    def test_baseline_is_legal_and_shift_differs(self):
        x, v, base = tech17.sample(np, 256, 9)
        allowed = x[:, 5:].reshape(256, 6, 7)[:, :, 6] > .5
        self.assertTrue(allowed[np.arange(256), base].all())
        self.assertTrue(np.isfinite(v[np.arange(256), base]).all())
        shifted = tech17.sample(np, 256, 9, shift=True)[0]
        self.assertFalse(np.array_equal(x, shifted))
        self.assertTrue(np.isneginf(v[~allowed]).all())


if __name__ == '__main__':
    unittest.main()
