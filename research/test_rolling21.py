import itertools
import random
import struct
import unittest
from . import replay19, rolling21, branch21


class RollingTests(unittest.TestCase):
    def test_window(self):
        rnd = random.Random(207)
        rows = [dict(net=rnd.choice([-0.,0.,rnd.uniform(-10,10)]),
                     revenue=rnd.uniform(-1,10),expenses=rnd.uniform(-10,10))
                for _ in range(24)]
        rows[8:11] = [rows[7]]*3
        for resource,index in itertools.product(replay19.KEYS,range(12)):
            spec={'resources':{resource:{'rule':[index,.75,.3 if index%2 else 0.]}}}
            w = rolling21.RollingBudget(spec,resource)
            for i,row in enumerate(rows):
                actual=w.push(119+i,row)
                if i==0:
                    self.assertIsNone(actual)
                else:
                    ref=replay19.predict(spec,resource,rows[:i+1])
                    self.assertEqual(struct.pack('d',ref),struct.pack('d',actual))

    def test_revision(self):
        spec={'resources':{'energy':{'rule':[8,1.,0.]}}}
        w=rolling21.RollingBudget(spec,'energy')
        row={'net':1.,'revenue':1.,'expenses':0.}
        w.push(11,row)
        row['revenue']=21.
        for m in [True,10,11,13]:
            self.assertRaises(ValueError,w.push,m,row)
        self.assertRaises(ValueError,w.push,12,dict(row,net=float('inf')))
        self.assertEqual(w.push(12,row),21.)

    def test_shock_identity(self):
        # New seeds must fail before touching device data.
        obj=object.__new__(branch21.Branches)
        obj._seed=1000
        obj.cp=None
        self.assertRaises(ValueError,obj.evaluate,None,1001)
