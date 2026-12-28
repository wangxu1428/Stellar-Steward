import random
import struct
import unittest
from research import lazy20 as fast, replay19 as ref


class LazyTests(unittest.TestCase):
    def test_frozen(self):
        randoms=random.Random(2048)
        h=[{k:randoms.uniform(-900,900) for k in ('net','revenue','expenses')}
           for _ in range(16)]
        for key in ref.KEYS:
            for i in range(12):
                model={'resources':{key:{'rule':[i,.75,.2 if i%2 else 0.]}}}
                for end in range(1,len(h)+1):
                    x=ref.predict(model,key,h[:end])
                    y=fast.predict(model,key,h[:end])
                    self.assertEqual(struct.pack('<d',x),struct.pack('<d',y))

    def test_guard(self):
        model={'resources':{'alloys':{'rule':[0,1.,0.]}}}
        row={'net':0.,'expenses':1.,'revenue':1.}
        for invalid in (float('nan'),float('inf'),True):
            with self.assertRaises(ValueError):
                fast.predict(model,'alloys',[row,dict(row,expenses=invalid)])
        for key,history in [('unknown',[row]),('alloys',[])]:
            with self.assertRaises(ValueError):
                fast.predict(model,key,history)
        self.assertEqual(fast.predict(model,'alloys',[dict(row,net=3)]),3.)

    def test_switch(self):
        model={'opening':{'p':{'alloys':{'countries':6,'coefficient':.5}}}}
        row={'net':0.,'expenses':1.,'revenue':1.}
        self.assertEqual(fast.predict(model,'alloys',[row],'p'),.5)
        with self.assertRaises(ValueError):
            fast.predict(model,'alloys',[row,row],'p')


if __name__=='__main__':
    unittest.main()
