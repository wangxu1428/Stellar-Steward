import unittest
import numpy as np
from . import linked22 as l
from . import industry14,ledger14
from lab import runway18


def fixture(n=3):
    s=industry14.example(24)
    def goods(v):
        return [v[k] for k in (0,1,2,3,6,5)]
    return {k:np.tile(row,(n,1)).astype(np.int64) for k,row in dict(
        stock=goods(s['stock']),net=goods(s['income']),
        buy=[1300,1300,1300,5200,2600],sell=[700,700,700,2800,1400],
        cap=[5]*5,jobs=[2,1,1],sites=[1,1],yard=[1,4,14,65],
        demand=[0,0,0],target=[2]).items()}


class LinkedTests(unittest.TestCase):
    def setUp(self):
        self.p=l.Planner()
        self.x=fixture()

    def test_industry_ledger(self):
        s=industry14.example(24)
        s['slots']=1
        s['stock']=[2000000]*7
        s['income']=[60000]*7
        self.x['stock'][:]=2000000
        self.x['net'][:]=60000
        full=self.p.full(self.x)
        for i,(job,site,hulls) in enumerate(l.PLANS):
            plan=[int(job==1),int(job==2),0,0 if site==1 else -1,
                  0 if site==2 else -1,-1,1 if hulls else -1,int(bool(hulls)),hulls]
            ref=industry14.ledger(s,plan)
            self.assertTrue(ref['feasible'])
            self.assertEqual(len(ref['ledger']),25)
            for m,row in enumerate(ref['ledger']):
                self.assertEqual(full['flow'][0,i,m].tolist(),
                                 [row['after_due'][k] for k in (0,1,2,3,6,5)])

    def test_war_and_orders(self):
        x=self.x
        x['stock'][:]=[500000,200000,10000,50000,30000,1000000]
        x['net'][:]=[0,0,0,0,0,0]
        x['demand'][:]=[10000,10000,0]
        y=self.p.full(x)
        for j,k in enumerate('MEFA'):
            path=y['flow'][0,0,:,j].tolist()
            self.assertEqual(y['orders'][0,0,j],min(ledger14._minimum_order(path),5))
        orders=y['orders'][0,0]
        months,_=runway18.runway([50000,200000,30000],
            [[1000*orders[k] for k in (3,1,4)]],[10000,10000,0])
        self.assertEqual(y['runway'][0,0,0],months+1)
        # Without the forge, imports alone hit the cap. Reassignment rescues it.
        self.assertEqual(l.Cache(self.p,range(3),x).decision(0)['proposal']['job'],'forge')
        x['jobs'][:,0]=0
        self.assertIsNone(l.Cache(self.p,range(3),x).decision(0)['proposal'])
        x['stock'][:,5]=0
        x['sell'][:]=0
        self.assertEqual(self.p.full(x)['runway'][0,0,0],0)

    def test_dirty_rows(self):
        x=self.x
        c=l.Cache(self.p,range(3),x)
        self.assertFalse(any(c.update(range(3),x).values()))
        for k,w in l.FIELDS.items():
            for j in range(w):
                x[k][1,j]=0 if x[k][1,j] else 1
                counts=c.update(range(3),x)
                self.assertLessEqual(max(counts.values()),1)
                if k=='sell':
                    self.assertEqual(counts['flow'],0)
                    self.assertEqual(counts['choice'],1)
                expected=self.p.full(x)
                for node,v in c.snapshot().items():
                    np.testing.assert_array_equal(v,expected[node])
        x['net'][:,2]+=1
        c.update(range(3),x)
        self.assertEqual(c.mode,'full')

    def test_rollback_and_staffing(self):
        c=l.Cache(self.p,range(3),self.x)
        before=c.decision(0)
        self.x['jobs'][0,0]=-1
        self.assertRaises(ValueError,c.update,range(3),self.x)
        self.assertEqual(c.decision(0),before)
        self.assertRaises(ValueError,c.update,(1,2,0),self.x)
        self.x['jobs'][0,0]=1
        self.x['yard'][0,0]=0
        c.update(range(3),self.x)
        a=c.snapshot()
        for j,(job,site,hulls) in enumerate(l.PLANS):
            if job and site:
                self.assertFalse(a['construction'][0,j])
            if hulls:
                self.assertFalse(a['reinforce'][0,j,0])

    def test_no_same_month_credit(self):
        x=self.x
        x['net'][:]=0
        x['stock'][:,0]=0
        x['stock'][:,5]=0
        x['net'][:,0]=-1000
        out=self.p.full(x)
        self.assertGreater(out['orders'][0,0,5:10].sum(),0)
        self.assertEqual(out['runway'][0,0,0],0)
        self.assertFalse((out['orders'][:,:,:5]*out['orders'][:,:,5:10]).any())
        x['buy'][:,0]=0
        self.assertEqual(self.p.full(x)['orders'][0,0,0],0)
