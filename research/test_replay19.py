"""Source-free controls for replay19, including strict temporal boundaries."""
import unittest
import numpy as np
if __package__:
    from . import replay19 as r
else:
    import replay19 as r


def point(t):
    return dict(revenue=25.+.1*t,expenses=20.,net=5.+.1*t,stock=250.+5*t+.05*t*(t+1))


class Replay(unittest.TestCase):
    def test_predict_before_close(self):
        points=[point(i) for i in range(121)]
        row=r.example(points,45,'energy')
        points[46]['stock']+=1000
        points[46]['net']=-500
        changed=r.example(points,45,'energy')
        self.assertEqual(row['signals'],changed['signals'])
        self.assertEqual(row['net'],changed['net'])
        self.assertAlmostEqual(changed['actual']-row['actual'],1000)

    def test_last_training_point_and_no_future_fit(self):
        points=[point(i) for i in range(121)]
        before=[r.example(points,i,'alloys') for i in range(120)]
        a=r.fit_one(np,before)
        for t in range(73,len(points)):
            points[t].update(stock=10000+t,revenue=0.,net=-20.)
        b=r.fit_one(np,[r.example(points,i,'alloys') for i in range(120)])
        self.assertEqual(a,b)
        self.assertEqual(a['train_cases'],59)
        self.assertEqual(a['calibration_cases'],12)

    def test_repeated_arms_do_not_multiply_support(self):
        points=[point(i) for i in range(121)]
        rows=[r.example(points,i,'food') for i in range(120)]
        self.assertEqual(r.fit_one(np,rows),r.fit_one(np,rows*3))

    def test_policy_delta_only_on_first_month(self):
        model={'opening':{'economic_policy':{'consumer_goods':{'coefficient':-.13,'countries':4}}},
               'resources':{'consumer_goods':{'rule':[0,1.,0.]}}}
        h=[point(0)]
        self.assertEqual(r.predict(model,'consumer_goods',h),5.)
        self.assertAlmostEqual(r.predict(model,'consumer_goods',h,switch='economic_policy'),1.75)
        self.assertIsNone(r.opening_effect(model,'drone_policy','consumer_goods',25.))
        self.assertRaises(ValueError,r.predict,model,'consumer_goods',h*2,switch='economic_policy')
        self.assertRaises(ValueError,r.predict,model,'consumer_goods',[])

    def test_sparse_policy_and_duplicates(self):
        fit=r.fit_switches(np,[(1,100.,-10.),(1,100.,-10.),(2,100.,-15.)])
        self.assertEqual(fit['countries'],2)
        self.assertIsNone(fit['coefficient'])
        self.assertRaises(ValueError,r.fit_switches,np,[(1,100.,-10.),(1,100.,10.)])
