"""CPU-side reference for the streaming path, including exact trace parity."""
import unittest
import torch
from .batch56 import expand,run,Stream
from .industrial56 import digest,simulate
from .test_industrial56 import sample


class StreamTests(unittest.TestCase):
    def test_copy_zero_is_the_same_projection(self):
        seats=[sample(),sample(True)]
        one=run(seats,1,16,'cpu')
        many=run(seats,5,16,'cpu')
        self.assertEqual(one['opening_trace'],many['opening_trace'])
        self.assertEqual(one['opening_trace'],digest(simulate(seats,16,device='cpu')))
        self.assertEqual(many['steps'],160)
        self.assertEqual(many['actual_openings'],2)
        self.assertEqual(many['violations'],0)

    def test_sums_match_every_record(self):
        seats=[sample(),sample(True)]
        b,labels=expand(seats,1,'cpu')
        c=Stream(b,labels)
        trace=simulate(seats,36,device='cpu')[0]
        for t,r in enumerate(trace):
            c.step()
            c.check(t+1)
            self.assertTrue(torch.equal(c.current,r))
        self.assertTrue(torch.equal(c.sums,trace.sum(0)))

    def test_detect_bad_account(self):
        b,labels=expand([sample()],1,'cpu')
        state=Stream(b,labels)
        state.step()
        state.current[:,0]+=1
        with self.assertRaises(ArithmeticError):
            state.check(1)
        with self.assertRaises(ArithmeticError):
            state.check(2)

    def test_gpu_replay_is_explicit(self):
        with self.assertRaises(ValueError):
            run([sample()],1,1,'cpu',True)
        with self.assertRaises(ValueError):
            run([sample()],0,1,'cpu')
