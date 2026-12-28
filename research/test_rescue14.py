import unittest
import numpy as np
from research import rescue14 as r


class Rescue(unittest.TestCase):
    def offer(self,s=1,c=2400,n=-8,t=3700,p=260,b=49,cap=25,left=12):
        return r.options(*(np.array([x]) for x in (s,c,n,t,p,b,cap)),left)

    def test_stress_50(self):
        # First-month stock of 1, monthly -8, no borrowing against +37.
        k,qty,mask=self.offer()
        self.assertEqual(qty[mask].tolist(),[8])
        self.assertFalse(mask[0,0])

    def test_39_final_bill(self):
        k,qty,mask=self.offer(s=120,c=24700,n=-6,t=3100,p=260,b=124,cap=20,left=1)
        self.assertEqual(qty[mask].tolist(),[11,20])

    def test_legal(self):
        for opts in (dict(p=0),dict(c=100),dict(t=-2600),dict(cap=2)):
            k,qty,mask=self.offer(**opts)
            self.assertEqual(qty[mask].tolist(),[0])

    def test_future_invariance(self):
        key,qty,mask=self.offer()
        self.assertTrue(mask.any())
        x=np.tile([2,20,260],(30,1))
        a=r.sample(np.random.default_rng(6),x,512)
        b=[v.copy() for v in a]
        b[0][:,1:]=-400
        def first(args):
            n,t,p,s,c,invoice,limit=args
            return r.options(s,c,n[:,0],t[:,0],p[:,0],invoice,limit,r.H)
        for u,v in zip(first(a),first(b)):
            np.testing.assert_array_equal(u,v)

    def test_identical_seed_and_frozen_eval(self):
        data=np.tile([1,24,260],(40,1))
        q=r.train(data,iterations=3,batch=64)
        clone=r.train(data,iterations=3,batch=64)
        np.testing.assert_array_equal(q,clone)
        r.compare(data,q,n=64)
        np.testing.assert_array_equal(q,clone)
        self.assertTrue(np.any(q))

    def test_does_not_buy_on_credit(self):
        x=np.tile([-20,100,260],(r.H,1))
        a=list(r.sample(np.random.default_rng(41),x,64))
        a[3][:]=1
        a[4][:]=100
        y=r.run(a,np.zeros((r.SIZE,4)))
        self.assertFalse(y['success'].any())
        self.assertFalse(y['spent'].any())
        self.assertFalse(y['months'].any())

    def test_paired_action_retains_prior_when_unobserved(self):
        data=np.tile([2,11,260],(24,1))
        policy=r.improve(data,iterations=1,batch=24)
        self.assertTrue((policy['policy']==-1).all())
        a=r.sample(np.random.default_rng(32),data,100)
        z=r.run(a,policy)
        spread=r.run(a,None,'spread')
        np.testing.assert_array_equal(z['success'],spread['success'])
        self.assertTrue(np.all(z['spent']<=spread['spent']))

    def test_pair_is_only_one_allowed_change(self):
        data=np.tile([0,15,260],(24,1))
        a=r.sample(np.random.default_rng(77),data,18)
        spread=r.run(a,None,'spread')
        again=r.run(a,None,'spread',intervene=(np.arange(18)%r.H,2))
        self.assertTrue((again['at']==-1).all())
        for k in spread:
            np.testing.assert_array_equal(spread[k],again[k])
