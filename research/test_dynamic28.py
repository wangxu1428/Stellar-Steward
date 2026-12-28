import unittest
import numpy as np
from . import dynamic28 as d

FIT=dict(offers={'0':1,'1':2,'11':1},changes=4,war_span=[35],gross_use=45,gap=22,
         alloy=28,science=126)


class TestDynamic(unittest.TestCase):
    def test_hidden_future(self):
        s,t,ts=d.prepare(FIT,100,17)
        t2=d.Tape(t.menus.copy(),t.onset+5,t.duration+20,t.demand+7)
        t2.menus[1:]=31
        a,b=[d.see(s,u,0,0) for u in (t,t2)]
        np.testing.assert_array_equal(d.features(a),d.features(b))
        np.testing.assert_array_equal(d.balance(a),d.balance(b))
        self.assertEqual(ts[-1],220)

    def test_monthly_oracle(self):
        for hard in (False,True):
            s,t,ts=d.prepare(FIT,256,7,hard)
            for i,month in enumerate(ts):
                v=d.see(s,t,i,month)
                orders=np.arange(256)%4
                count=(ts+(240,))[i+1]-month
                new=d.advance(v,orders,count,t)
                a,r,short=s.alloy.copy(),s.research.copy(),s.short.copy()
                for k in range(count):
                    active=(month+k>=t.onset)&(month+k<t.onset+t.duration)
                    a+=s.forge+(k>=12)*3*(orders%2)-active*t.demand
                    r+=s.lab+(k>=12)*4*(1-orders%2)
                    short+=np.maximum(0,-a)
                    a=np.maximum(a,0)
                for x,y in zip((a,r,short),(new.alloy,new.research,new.short)):
                    np.testing.assert_array_equal(x,y)
                self.assertFalse(np.any(d.pick(v,orders)&s.learned))
                s=new

    def test_training_targets(self):
        case=d.prepare(FIT,90,43)
        s,h=d.play(case,d.balance,True)
        for i,(_,orders) in enumerate(h):
            idx=np.arange(90)
            y=d.counterfactual(case,h,i,idx)
            np.testing.assert_array_equal(y[idx,orders],d.value(s))

    def test_cards(self):
        s,t,ts=d.prepare(FIT,4,1)
        v=d.see(s,t,0,0)._replace(cards=np.array([0,3,5,16]))
        order=np.arange(4)
        np.testing.assert_array_equal(d.pick(v,order),[0,2,4,16])
        with self.assertRaises(ValueError):
            d.advance(v,order+1,22,t)
