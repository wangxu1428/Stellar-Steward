"""Sanity checks for depth, repeated fills and simultaneous tariff changes."""
from unittest import TestCase
import torch
from .calendar56 import S,advance,curve,reconstruct,value,day
from .balance56 import tariffs,shared
from .quotes56 import walk


class Calendar(TestCase):
    def test_truncation_and_reversibility(self):
        values=torch.tensor([-1000000,-333333,333333,9999999])
        self.assertEqual(advance(values,30).tolist(),[-980118,-321282,275227,9831128])
        self.assertEqual(day(torch.tensor([-29999,0,29999])).tolist(),[0,0,0])
        self.assertTrue(torch.equal(advance(advance(values,13),17),advance(values,30)))
        with self.assertRaises(ValueError):
            advance(values,31)

    def test_crossing_impact_differs_from_sealed_treatment(self):
        x=advance(torch.tensor(-103711),29)
        self.assertEqual(int(x),-94232)
        n=torch.tensor(10)
        gross,last=curve(x,n)
        self.assertEqual(int(value(gross,n,30)),-138006294)
        self.assertEqual(int(day(last)),1683545)
        self.assertNotEqual(int(walk(x,n)[1]),int(last))
        self.assertEqual(int(curve(torch.tensor(-60000),torch.tensor(1))[1]),0)
        self.assertEqual(int(curve(torch.tensor(-30000),torch.tensor(1))[1]),S)
        self.assertEqual(int(curve(torch.tensor(S),torch.tensor(-1))[1]),-30000)

    def test_capacity_and_sale_rounding(self):
        gross,price=curve(torch.tensor([399*S,-80*S,0]),torch.tensor([3,-2,0]))
        self.assertEqual(gross.tolist(),[1499*S,40*S,0])
        self.assertEqual(price.tolist(),[400*S,-80*S,0])
        self.assertEqual(int(value(torch.tensor(101*S),torch.tensor(-1),30)),70*S)

    @staticmethod
    def month():
        volume=torch.zeros((1,1,1,22),dtype=torch.long)
        depth=torch.zeros((1,2,1,11),dtype=torch.long)
        quote=torch.zeros((1,2,1,22),dtype=torch.long)
        quote[...,:11]=130
        quote[...,11:]=70
        return volume,depth,quote

    def test_empty_unsolved_and_invalid_lots(self):
        v,d,q=self.month()
        self.assertFalse(reconstruct(v,d,q,4).account.any())
        v[...,1]=100*S
        self.assertFalse(reconstruct(v,d,q,4).certain.any())
        for invalid in [2,20100*S,-100*S]:
            v[...,1]=invalid
            with self.assertRaises(ValueError):
                reconstruct(v,d,q)
        v[...,1]=v[...,12]=100*S
        with self.assertRaises(ValueError):
            reconstruct(v,d,q)
        with self.assertRaises(ValueError):
            reconstruct(v,d,q,1)

    def test_two_separate_days(self):
        v,d,q=self.month()
        v[...,1]=200*S
        n=torch.tensor(1)
        gross,one=curve(torch.tensor(0),n)
        later,two=curve(advance(one,19),n)
        d[0,1,0,1]=advance(two,8)
        p=reconstruct(v,d,q)
        self.assertTrue(bool(p.two[0]))
        self.assertLessEqual(int(p.low),int(value(gross,n,30)+value(later,n,30)))
        self.assertGreaterEqual(int(p.high),int(value(gross,n,30)+value(later,n,30)))

    def test_schedule_does_not_accept_a_cash_observation(self):
        v,d,q=self.month()
        v[...,11]=v[...,13]=5000*S
        v[...,4]=525*S
        q[:,1,:,:11]=120
        q[:,1,:,11:]=80
        for i,first,last in [(0,-1602517,-4513646),(2,-2628479,-5546403),(4,4663532,8740857)]:
            d[0,:,0,i]=torch.tensor([first,last])
        p=reconstruct(v,d,q,4)
        self.assertFalse(bool(p.certain))
        self.assertEqual(p.size.tolist(),[1,1,3])
        matrix=shared(p,d,q)[0,0,0]
        self.assertEqual(tuple(matrix.shape),(2,31))
        self.assertTrue(bool((matrix[:,:-1]>=matrix[:,1:]).all()))
        self.assertEqual(int(matrix[:,0].max()),int(p.high))
        self.assertEqual(int(matrix[:,-1].min()),int(p.low))
        self.assertTrue(bool((matrix==61264442).any()))
        with self.assertRaises(ValueError):
            tariffs(torch.tensor(0),torch.tensor(0),7,8,30,20)
