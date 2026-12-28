"""CPU contract tests for the portable offline fitter."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np

if __package__:
    from . import fit17 as f
else:
    import fit17 as f


class Toy:
    DOMAIN='toy'
    NAMES=('left','right','expensive')

    @staticmethod
    def sample(xp,n,seed,shift=False):
        x=xp.random.RandomState(seed).normal(size=(n,2)).astype(xp.float32)
        x[:,1]=2 if shift else 1
        y=xp.stack((-x[:,0],x[:,0],xp.full(n,-xp.inf)),axis=1)
        return x,y,xp.zeros(n,dtype=xp.int64)


class Fit(unittest.TestCase):
    def test_learns_and_round_trips(self):
        data=f.sample(Toy,np,1024,10)
        frozen=f.fit(np,data,seed=3,epochs=8,batch=128)
        held=f.sample(Toy,np,512,20,shift=True)
        metrics=f.score(np,frozen,held)
        self.assertGreater(metrics['optimal_rate'],.90)
        self.assertGreater(metrics['gain'],0)
        self.assertEqual(metrics['wins']+metrics['ties']+metrics['losses'],512)
        with TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'work/tmp') as tmp:
            path=Path(tmp)/'toy.npz'
            f.save(np,frozen,Toy,path)
            reload=f.load(np,Toy,path)
            np.testing.assert_array_equal(f.predict(np,frozen,held[0],np.isfinite(held[1])),
                                          f.predict(np,reload,held[0],np.isfinite(held[1])))
            class Swapped(Toy):
                NAMES=tuple(reversed(Toy.NAMES))
            with self.assertRaises(ValueError):
                f.load(np,Swapped,path)

    def test_invalid_inputs(self):
        for kind in ('bad_index','forbidden','all_missing','nan','inf','bad_type'):
            class Bad(Toy):
                @staticmethod
                def sample(xp,n,seed,shift=False):
                    x,v,b=Toy.sample(xp,n,seed,shift)
                    if kind=='bad_index':b[0]=-1
                    if kind=='forbidden':b[0]=2
                    if kind=='all_missing':v[0]=-np.inf
                    if kind=='nan':x[0]=np.nan
                    if kind=='inf':v[0,0]=np.inf
                    if kind=='bad_type':b=b.astype(float)
                    return x,v,b
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                f.sample(Bad,np,12,0)

    def test_mask_and_ties(self):
        x,y,b=f.sample(Toy,np,15,14)
        obj=f.fit(np,(x,y,b),seed=12,epochs=2,batch=8)
        ok=np.zeros(y.shape,bool)
        ok[:,2]=True
        np.testing.assert_array_equal(f.predict(np,obj,x,ok),np.full(15,2))
        with self.assertRaises(ValueError):
            f.predict(np,obj,x,~np.ones(y.shape,bool))
        y[:]=5
        report=f.score(np,obj,(x,y,b))
        self.assertEqual(report['optimal_rate'],1)
        self.assertEqual(report['gain'],0)
        self.assertEqual(report['ties'],15)
