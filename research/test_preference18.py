import unittest
import numpy as np
from research import preference18 as p


class PreferenceTests(unittest.TestCase):
    def test_frozen_scores_and_mask(self):
        x=np.random.default_rng(1666).normal(size=(96,25))
        old=np.zeros((96,8))
        old[:,2]=-np.inf
        y=old.copy()
        y[:48,1]=6
        y[48:,0]=1
        initial=old.copy()
        train=x,old,y
        params=p.fit(np,train,.25,steps=12)
        new=p.apply_adapter(np,x,old,params)
        np.testing.assert_array_equal(old,initial)
        self.assertTrue(np.isneginf(new[:,2]).all())
        self.assertTrue((new.argmax(1)!=2).all())
        report=p.evaluate(np,train,{'new':params})
        m=report['new']
        self.assertEqual(m['correct'],48+m['repaired']-m['regressed'])
        self.assertGreater(m['repaired'],0)
        params[1][0]=0
        self.assertRaises(ValueError,p.apply_adapter,np,x,old,params)

    def test_teacher_free_inference(self):
        x=p.war.war17.sample(np,32,12412,shift=True)[0]
        frozen=p.r.train(np,'war17',128,12102)
        _,models=p.run(np,frozen,n=48,draws=3,fast=False,steps=5)
        actions=p.predict(np,frozen,x,models['paired'])
        self.assertTrue(p.r.legal(np,'war17',x)[np.arange(32),actions].all())
