import unittest
import numpy as np
from research import campaign19 as c,speed19 as s,graph19


class ExactRoutingTests(unittest.TestCase):
    def test_locked_stack(self):
        for rejected in ['fma','coalesce','prior','thin','partition']:
            self.assertNotIn(rejected,c.FULL)
        self.assertIn('ids[slot]',s.source(c.FULL,True))
        self.assertNotIn('ids[slot]',s.source(c.FULL,False))
        self.assertRaises(ValueError,s.source,('bogus',))
        self.assertRaises(ValueError,c.run,np,count=7)
        self.assertRaises(ValueError,c.verify,np,rounds=1)

    def test_exact_not_approximate(self):
        x=np.array([1.,-np.inf])
        y=np.array([np.nextafter(1.,2.),-np.inf])
        self.assertEqual(s.compare(np,(x,),(y,)),[1])
        self.assertRaises(ValueError,s.compare,np,(x,),())
        self.assertRaises(ValueError,s.compare,np,(x,),(y[:1],))

    def test_graph_arithmetic(self):
        t=graph19.t
        x=t.p.war.war17.sample(np,256,109,shift=True)[0]
        base=t.r.train(np,'war17',256,9911)
        _,models=t.p.run(np,base,n=64,draws=4,fast=False,steps=4)
        params=models['paired']
        a,h=graph19.ordered(np,x,base,params)
        actual=np.where(t.r.legal(np,'war17',x),a+(h@params[2])@params[3],-np.inf)
        np.testing.assert_array_equal(actual,t.original(np,base,x,params))

    def test_summary(self):
        choices=np.array([[0,0,1],[2,1,2],[0,1,1]])
        values=np.array([[1.,2.,3.]]*3)
        metrics=c.summarize(np,(choices,values,values/2,None,None),1)
        self.assertEqual(metrics['mean'],dict(mean=2.,low_decile=1.,changed=2))
        self.assertEqual(metrics['three']['changed'],0)


if __name__=='__main__':
    unittest.main()
