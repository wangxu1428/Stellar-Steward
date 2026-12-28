import unittest

import numpy as np

from research import sprint36 as s


class SprintTests(unittest.TestCase):
    def test_priorities(self):
        # Faster on the primary case cannot buy a regression on a passed check.
        x = np.array([[[235,235,235],[237,237,241]],
                      [[190,190,232],[241,238,241]],
                      [[234,235,234],[237,237,240]]])
        np.testing.assert_array_equal(s.choose(x), [2,0,2])
        with self.assertRaises(ValueError):
            s.choose(np.zeros_like(x))

    def test_jobs_only(self):
        path = np.array([[0,7],[9,0],[3,9]])
        count=0
        for trial in s.swap_paths(path):
            count+=1
            np.testing.assert_array_equal(path//2,trial//2)
            np.testing.assert_array_equal((path%2).sum(0),(trial%2).sum(0))
        self.assertEqual(count,4)
