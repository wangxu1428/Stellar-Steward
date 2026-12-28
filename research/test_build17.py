import unittest
import numpy as np

from . import build17


class Build17Test(unittest.TestCase):
    def test_reproducible_and_shapes(self):
        a = build17.sample(np, 32, 17)
        b = build17.sample(np, 32, 17)
        for x, y in zip(a, b):
            np.testing.assert_array_equal(x, y)
        self.assertEqual(a[0].shape, (32, len(build17.FEATURE_NAMES)))
        self.assertEqual(a[1].shape, (32, len(build17.NAMES)))
        self.assertEqual(a[2].dtype, np.int32)

    def test_legality_baseline_and_finite(self):
        f, v, b = build17.sample(np, 257, 3, shift=True)
        self.assertTrue(np.all(np.isfinite(f)))
        self.assertTrue(np.all(np.isfinite(v) | np.isneginf(v)))
        self.assertTrue(np.all(np.isfinite(v[np.arange(len(b)), b])))
        self.assertTrue(np.all(b >= 0))

    def test_shift_changes_distribution(self):
        normal = build17.sample(np, 128, 4)[0]
        hard = build17.sample(np, 128, 4, shift=True)[0]
        self.assertGreater(float(normal[:, 1].mean()), float(hard[:, 1].mean()))


if __name__ == "__main__":
    unittest.main()
