import unittest
import numpy as np
from . import tools32 as e
from .test_dynamic28 import FIT
d=e.sim


class ToolTests(unittest.TestCase):
    def test_hidden_tape(self):
        s,t,ts=d.prepare(FIT,32,21)
        future=d.Tape(t.menus.copy(),t.onset+23,t.duration+41,t.demand+50)
        future.menus[1:]=31
        x,y=[d.see(s,u,0,0) for u in (t,future)]
        self.assertEqual(e.observe(x),e.observe(y))
        np.testing.assert_array_equal(e.mask(x),e.mask(y))

    def test_same_tools_same_economy(self):
        case=d.prepare(FIT,256,791,True)
        for policy in [d.forecast,d.balance,d.reactive]:
            expected,path=d.play(case,policy,True)
            h=np.array([2*np.searchsorted(e.BITS,d.pick(v,a))+a%2 for v,a in path])
            got=e.replay(case,h)
            for x,y in zip(expected,got):
                np.testing.assert_array_equal(x,y)
            w,_=e.ablate(case,h,d.score(got))
            self.assertFalse(np.any(w&~d.score(got)))

    def test_sampling_and_mask(self):
        group=e.repeat(d.prepare(FIT,23,19),5)
        s,t,ts=group
        v=d.see(s,t,0,0)
        self.assertTrue(np.all(e.mask(v).any(1)))
        self.assertEqual(len(set(e.observe(v)[:5])),1)
        for a in (np.full(115,-1),np.full(115,12),(~e.mask(v)).argmax(1)):
            with self.assertRaises(ValueError):
                e.dispatch(v,a,22,t)
