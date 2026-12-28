import unittest
import numpy as np
if __package__:
    from . import warstress18 as s
else:
    import warstress18 as s


class WarStress(unittest.TestCase):
    def setUp(self):
        self.x=s.war17.sample(np,128,521,True)[0]
        self.x[:,13]=.8

    def test_target_changes_only_blockade(self):
        x=self.x.copy()
        x[:,10]=0
        low=s.simulate(np,x)
        x[:,10]=1.25
        high=s.simulate(np,x)
        other=[i for i in range(8) if i!=4]
        np.testing.assert_array_equal(low['utility'][:,other],high['utility'][:,other])
        self.assertTrue(np.all(high['utility'][:,4]>low['utility'][:,4]))
        self.assertTrue(np.all(low['interdiction']==0))
        self.assertTrue(np.all(low['opportunity'][:,4]>0))

    def test_stock_and_delivery(self):
        x=self.x.copy()
        x[:,2]=3000
        x[:,7]=1
        x[:,8]=0
        one=s.simulate(np,x)
        x[:,8]=1
        mega=s.simulate(np,x)
        self.assertTrue((mega['delivered'][:,3]>one['delivered'][:,3]).all())
        self.assertTrue(np.all(mega['delivered'][:,3]<=15*.42*3.5+1.e-6))
        x[:,2:6]=0
        broke=s.simulate(np,x)
        self.assertFalse(np.isfinite(broke['utility'][:,3]).any())
        self.assertTrue((broke['delivered']==0).all())
        self.assertTrue((broke['stock']>=0).all() and (broke['energy']>=0).all())
        self.assertTrue((broke['reserve_penalty']>0).all())

    def test_different_future_same_policy(self):
        frozen=s.plan(np,self.x)
        a=s.simulate(np,self.x,shock=s.shock(np,len(self.x),61))
        b=s.simulate(np,self.x,shock=s.shock(np,len(self.x),62))
        self.assertFalse(np.array_equal(a['utility'],b['utility']))
        np.testing.assert_array_equal(s.plan(np,self.x),frozen)
        self.assertTrue(np.isfinite(a['utility'][np.arange(len(self.x)),frozen]).all())
        np.testing.assert_array_equal(np.isfinite(a['utility']),s.r.legal(np,'war17',self.x))

    def test_opportunity_cost_and_loss_change_utility(self):
        a=s.simulate(np,self.x,shock=(.8,.8,1.))
        b=s.simulate(np,self.x,shock=(1.2,1.2,1.))
        self.assertGreater(b['losses'][:,4].mean(),a['losses'][:,4].mean())
        self.assertLess(b['utility'][:,4].mean(),a['utility'][:,4].mean())
        self.assertTrue((b['losses']>=0).all())
