import unittest
import numpy as np
from .shared32 import FrozenBatch


class PrefixTests(unittest.TestCase):
    def test_exact(self):
        x=np.random.default_rng(32).standard_normal((31,17,12)).astype('float16')
        x[:,:6]=x[0,:6]
        for n in (0,6,7,17):
            batch=FrozenBatch(x,n)
            use=6 if n==6 else 0
            self.assertEqual(batch.nbytes,2*12*(use+31*(17-use)))
            rows=[17,2,1,2,24,30]
            self.assertEqual(batch.gather(rows).tobytes(),x[rows].tobytes())
            with self.assertRaises(ValueError):
                batch.gather(1)

    def test_negative_zero(self):
        x=np.zeros((12,3,2),dtype='float32')
        x[10,0,0]=-0.
        batch=FrozenBatch(x,3)
        self.assertEqual(batch.nbytes,x.nbytes)
        self.assertEqual(batch.gather([10,2]).tobytes(),x[[10,2]].tobytes())

    def test_zero_rows(self):
        with self.assertRaises(ValueError):
            FrozenBatch(np.ones((0,1,1)),1)
