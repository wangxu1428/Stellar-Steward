import unittest
import numpy as np
from . import trace28 as tr
from .test_dynamic28 import FIT


class Transfer(unittest.TestCase):
    def test_no_current_month_leak(self):
        x=np.array([80,1,82,2])
        self.assertEqual(tr.history_keys(x,45),['','','10','01'])
        y=x.copy()
        y[2:]=0
        self.assertEqual(tr.history_keys(x,45)[:3],tr.history_keys(y,45)[:3])

    def test_constant_pressure_matches_simulator(self):
        s,t,ts=tr.d.prepare(FIT,100,291,True)
        t=t._replace(onset=np.full(100,53),duration=np.full(100,78),demand=np.full(100,53))
        pressure=np.zeros(240,dtype=int)
        pressure[53:131]=53
        actual=tr.replay(s,t,ts,tr.forecast,pressure)
        expect=tr.d.play((s,t,ts),tr.forecast)[0]
        for x,y in zip(actual,expect):
            np.testing.assert_array_equal(x,y)

    def test_lagged_fit(self):
        m=tr.learn_pressure([dict(initial=np.array([80,2,72,1]),actual=np.zeros(4))],45)
        self.assertEqual(m,{'10':72,'01':1})
