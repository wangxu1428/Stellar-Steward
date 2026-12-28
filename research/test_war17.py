import unittest
import numpy as np

from . import war17


class War17Test(unittest.TestCase):
    def test_shapes_reproducible_and_legal_baseline(self):
        a = war17.sample(np, 257, 17)
        b = war17.sample(np, 257, 17)
        self.assertEqual(a[0].shape, (257, len(war17.FEATURE_NAMES)))
        self.assertEqual(a[1].shape, (257, len(war17.NAMES)))
        np.testing.assert_array_equal(a[0], b[0])
        np.testing.assert_array_equal(a[1], b[1])
        np.testing.assert_array_equal(a[2], b[2])
        self.assertEqual(a[0].dtype, np.float32)
        self.assertEqual(a[1].dtype, np.float32)
        self.assertEqual(a[2].dtype, np.int32)
        self.assertTrue(np.all(np.isfinite(a[1]) | np.isneginf(a[1])))
        self.assertTrue(np.all(np.isfinite(a[0])))
        rows = np.arange(257)
        self.assertTrue(np.all(np.isfinite(a[1][rows, a[2]])))

    def test_shift_and_empty(self):
        normal = war17.sample(np, 64, 9)[0]
        hard = war17.sample(np, 64, 9, shift=True)[0]
        self.assertFalse(np.allclose(normal, hard))
        f, v, base = war17.sample(np, 0, 2)
        self.assertEqual(f.shape[0], v.shape[0])
        self.assertEqual(base.dtype, np.int32)


if __name__ == "__main__":
    unittest.main()
