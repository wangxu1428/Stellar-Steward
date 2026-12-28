import unittest
from .economy30 import Quote,exchange,swap,project
from .scenarios30 import production_example
from .finance30 import structure,rollout,STATES
import numpy as np


class Fiscal(unittest.TestCase):
    def test_advanced_resource(self):
        q={'alloys':Quote(5.2,2.8,True,True),'sr_zro':Quote(26,14,True,True)}
        stock={'alloys':40}
        order=swap(stock,0,q,'alloys','sr_zro',2,20)
        self.assertEqual(order,{'alloys':-19,'sr_zro':2})
        after,w,_=exchange(stock,0,q,order)
        self.assertAlmostEqual(w,1.2)
        self.assertEqual(after,{'alloys':21,'sr_zro':2})
        self.assertEqual(stock,{'alloys':40})
        with self.assertRaises(ValueError):
            swap(stock,0,q,'alloys','sr_zro',2,22)
        with self.assertRaises(ValueError):
            Quote(26,14,False,True).cost(1)

    def test_roundtrip(self):
        q={'food':Quote(1.3,.7,True,True,.005,100)}
        s,w,_=exchange({},100,q,{'food':30})
        s,w,_=exchange(s,w,q,{'food':-30})
        self.assertLess(w,82)
        self.assertEqual(s['food'],0)
        with self.assertRaises(ValueError):
            exchange({},0,q,{'food':-5})

    def test_goal_flip(self):
        weights=dict(science=.2,traditions=.2,agenda=.2,fleet=.2,ship_cost=1.,output=1.)
        self.assertLess(production_example(weights)['change'],0)
        self.assertGreater(production_example(dict(weights,fleet=2))['change'],0)

    def test_tail(self):
        t={'food':dict(stages=[(25,dict(growth=-.2))],options={'farm':dict(output=.5)})}
        row=dict(income=10,expense=10,recovery_cost=2)
        x=project(t,'food','farm',{'growth':10,'output':8},15,0,12,[row]*6)
        self.assertEqual(len(x['months']),4)
        self.assertEqual(x['modifier_value'],8)
        self.assertEqual(x['restoration'],8)
        self.assertTrue(x['cleared'])

    def test_inventory_and_debt(self):
        *_,legal,nxt=structure()
        self.assertFalse(legal[0,3])
        self.assertTrue(np.all((nxt[legal]>=0)&(nxt[legal]<STATES)))
        self.assertTrue(np.all((nxt>=0)&(nxt<STATES)))
        no_bonus=[10,7,10,0,1000,0,0,0,0]
        score,path=rollout(no_bonus,np.zeros((4,STATES),dtype=int),stock=0)
        self.assertLessEqual(score,-40)
        self.assertEqual(path[1][3],15)
