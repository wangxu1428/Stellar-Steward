import unittest

import numpy as np

from research import risk36 as r


class ReserveTest(unittest.TestCase):
    fit = dict(offers={"0":1},changes=1,gap=22,gross_use=45,war_span=[35],alloy=29,science=125)

    def test_hidden_tape(self):
        s,t,ts = r.sim.prepare(self.fit,20,174)
        alt = t._replace(onset=t.onset+20, duration=t.duration*2)
        np.testing.assert_array_equal(r.reserve((s,t,ts),self.fit)[1][0],
                                      r.reserve((s,alt,ts),self.fit)[1][0])

    def test_speed_counts_sustained_goals_only(self):
        s,t,ts = r.sim.prepare(self.fit,2,50)
        s=s._replace(alloy=np.array([40,40]),reserve=np.array([50,5000]),
                     target=np.array([10,10]),lab=np.array([10,10]),forge=np.array([1,1]))
        t=t._replace(onset=np.array([10,10]),duration=np.array([5,5]),demand=np.array([2,2]))
        actions=np.zeros((len(ts),2),int)
        # Touches 50 at month 10, falls back, finally recovers at 20.
        np.testing.assert_array_equal(r.finish((s,t,ts),actions),[20,241])
        np.testing.assert_array_equal(r.sim.score(r.e.replay((s,t,ts),actions)),[True,False])
