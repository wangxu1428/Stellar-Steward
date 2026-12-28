import unittest
import numpy as np
from research import infer19 as i


class Compare(unittest.TestCase):
    def test_algebra_and_mask(self):
        x=i.p.war.war17.sample(np,321,304,shift=True)[0]
        dim=next(i.r._design(np,'war17',x))[2].shape[-1]
        rng=np.random.default_rng(8)
        model=dict(module='war17',**{f'a{j}':rng.normal(size=dim) for j in range(8)})
        params=(np.zeros(25),np.ones(25),rng.normal(size=(26,3)),rng.normal(size=(3,8)))
        layers=i.prepare(np,model,params)
        old=i.original(np,model,x,params)
        feat,mask=i.encode(np,x,params)
        for val in (i.factorized(np,feat,mask,layers),i.project(np,feat,mask,layers['f64'])):
            diff=i.compare(np,old,val)
            self.assertEqual(diff['flips'],0)
            self.assertLess(diff['max_abs'],1.e-10)
        np.testing.assert_array_equal(old.argmax(1),i.p.predict(np,model,x,params))

    def test_report_low_precision_flip(self):
        x=np.array([[1.,1.00001,-np.inf]])
        report=i.compare(np,x,x.astype(np.float16))
        self.assertEqual(report['flips'],1)
        self.assertGreater(report['max_abs'],0)
        self.assertRaises(ValueError,i.compare,np,x,np.zeros(x.shape))
        self.assertRaises(ValueError,i.compare,np,x,np.full_like(x,np.nan))

    def test_timing_calls(self):
        visits=[]
        y,ms=i.measure(np,lambda:visits.append(1) or 5,3)
        self.assertEqual(y,5)
        self.assertGreaterEqual(ms,0)
        self.assertEqual(len(visits),4)
