from decimal import Decimal
import unittest
from .expiry42 import counts,direct
from .timing42 import Budget,clock_trace,phase_trace


class Timing(unittest.TestCase):
    def test_scalar_exhaustion(self):
        for n in (1,3,7):
            self.assertEqual(counts(n),direct(n))

    def test_pulse_after_accounting(self):
        b=Budget({'rate':'5.04'},day=29)
        calls=[]
        def due(s):
            calls.append(s.observe())
            s.change('rate',2)
            calls.append(s.observe())
        def pulse(s):
            calls.append(s.observe())
            s.change('rate',0)
            calls.append(s.observe())
        b.tick(due,pulse,lambda s:calls.append(s.observe()))
        five=Decimal('5.04')
        self.assertEqual(calls,[(0,0,0),(0,0,0),(five,)*3,(five,)*3,(0,five,five)])
        for _ in range(30):
            b.tick()
        self.assertEqual(b.observe(),(0,0,five))

    def test_unique_refresh_and_expiry(self):
        b=Budget({'a':7,'b':-2},day=27)
        b.change('a',1)
        b.change('a',2)
        b.change('b',3)
        b.tick()
        self.assertEqual(b.visible,5)
        b.tick()
        self.assertEqual(b.visible,-2)
        b.tick()
        self.assertEqual(b.stock,0)
        with self.assertRaises(ValueError):
            b.change('a',-2)

    def test_month_end_traces(self):
        for trace,monthly in [(clock_trace,[7,18,0,0,0]),(phase_trace,[0,13,13,0,0,17,13,13,13,0])]:
            r=trace()
            self.assertEqual([x[3] for x in r if x[1]=='monthly'],monthly)
            self.assertEqual(r[-3][4],sum(monthly))
