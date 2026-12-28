"""Held-out, feasibility and world-permutation checks for policy distillation."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np
if __package__:
    from . import robust18 as r
else:
    import robust18 as r


class Robust(unittest.TestCase):
    def test_opening_legality_matches_labels(self):
        for name,module in r.MODULES.items():
            for shift in (False,True):
                x,y,_=module.sample(np,2048,1421,shift)
                np.testing.assert_array_equal(r.legal(np,name,x),np.isfinite(y))

    def test_held_out_and_round_trip(self):
        for name,module in r.MODULES.items():
            p=r.train(np,name,2048,301)
            x,y,b=module.sample(np,1024,510,True)
            chosen=r.predict(np,p,x)
            rows=np.arange(len(x))
            self.assertTrue(np.isfinite(y[rows,chosen]).all())
            self.assertGreater(y[rows,chosen].mean(),y[rows,b].mean())
            with TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'work/tmp') as tmp:
                path=Path(tmp)/'policy.npz'
                r.save(np,p,path)
                q=r.load(np,name,path)
                np.testing.assert_array_equal(r.predict(np,q,x),chosen)
                other='war17' if name=='pop17' else 'pop17'
                self.assertRaises(ValueError,r.load,np,other,path)
            self.assertRaises(ValueError,r.predict,np,p,x,np.zeros(y.shape,bool))
            self.assertRaises(ValueError,r.predict,np,p,x[:,1:])

    def test_permutation_equivariance(self):
        p=r.train(np,'pop17',1024,41)
        x,_,_=r.MODULES['pop17'].sample(np,512,606,True)
        swap=x.copy()
        swap[:,:30]=x[:,:30].reshape(-1,3,10)[:,[2,0,1]].reshape(-1,30)
        mapping=[4,5,1,0,3,2,12,13,14,6,7,8,9,10,11]
        np.testing.assert_allclose(r.scores(np,p,swap),r.scores(np,p,x)[:,mapping],atol=1e-8,rtol=1e-8)
        np.testing.assert_array_equal(r.legal(np,'pop17',swap),r.legal(np,'pop17',x)[:,mapping])

    def test_no_forbidden_choice_even_with_external_mask(self):
        p=r.train(np,'war17',512,51)
        x,_,_=r.MODULES['war17'].sample(np,64,601)
        x[:,13]=.25
        only_blockade=np.zeros((len(x),8),bool)
        only_blockade[:,4]=True
        self.assertRaises(ValueError,r.predict,np,p,x,only_blockade)
        only_blockade[:,0]=True
        np.testing.assert_array_equal(r.predict(np,p,x,only_blockade),np.zeros(len(x)))
