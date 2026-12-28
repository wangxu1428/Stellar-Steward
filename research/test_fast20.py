"""Device-independent validation of the sort network and routing contract."""
import itertools
import unittest
import numpy as np
from research import fast20 as f


class NetworkTests(unittest.TestCase):
    def test_stages(self):
        rng = np.random.default_rng(20262)
        x = np.vstack([rng.normal(size=(256,128)),
                       rng.integers(-2,3,size=(64,128)),
                       np.arange(128), np.arange(127,-1,-1),
                       np.full(128,-np.inf)])
        expected = np.sort(x,axis=1)
        ix = np.arange(128)
        for size,step in f.network():
            y = x[:,ix ^ step]
            down = ((ix & size) != 0) == ((ix & step) != 0)
            x = np.where(down,np.minimum(x,y),np.maximum(x,y))
        np.testing.assert_array_equal(x,expected)

    def test_routing(self):
        for a,b,c in itertools.product(range(8),repeat=3):
            out=[]
            if a==b:
                out.append(1)
            if a==c or (b==c and a!=b):
                out.append(2)
            unique = [i for i,x in enumerate((a,b,c)) if x not in (a,b,c)[:i]]
            self.assertEqual(sorted(unique+out),[0,1,2])

    def test_validation(self):
        self.assertRaises(ValueError,f.tail_source,8,True)
        self.assertRaises(ValueError,f.tail_source,4,False)
        self.assertRaises(ValueError,f.lowest,np,np.zeros((1,128,3)),None,True,128)
        self.assertRaises(ValueError,f.lowest,np,np.zeros((1,127,8)),None,False,128)
        self.assertRaises(ValueError,f.lowest,np,np.zeros((1,128,8)),None,False,31)
        self.assertRaises(ValueError,f.trial,np,np.zeros((17,16)),18400)
        self.assertRaises(ValueError,f.trial,np,np.zeros((1024,16)),18400,mode='wrong')


if __name__ == '__main__':
    unittest.main()
