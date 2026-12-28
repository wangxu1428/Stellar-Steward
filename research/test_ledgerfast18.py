"""Compare both sample streams against the original Python integer oracle.

python -B -m research.test_ledgerfast18  # full 65,536-case timings
"""
import json
import time
import unittest
import numpy as np
if __package__:
    from . import ledger14 as old,ledgerfast18 as fast
else:
    import ledger14 as old,ledgerfast18 as fast


def scalar(x):
    return np.asarray([old._reference(row.tolist()) for row in x],dtype=np.int64)


class Ledger(unittest.TestCase):
    def test_original(self):
        for seed in [4,old.SEED]:
            x=np.asarray(list(old.scenarios(2077,seed)),dtype=np.int64)
            np.testing.assert_array_equal(fast.reference(x),scalar(x))

    def test_generated(self):
        n=8195
        x=fast.generate(n,14)
        np.testing.assert_array_equal(x,fast.generate(n,14))
        traps=np.array([row for _,row in old.traps()])
        np.testing.assert_array_equal(x[:len(traps)],traps)
        self.assertTrue(x.flags.c_contiguous)
        np.testing.assert_array_equal(fast.reference(x),scalar(x))
        for row in x[len(traps):len(traps)+256]:
            old.scenario(stock=row[:6].tolist(),income=row[6:12].tolist(),
                         build0=row[12:18].tolist(),build1=row[18:24].tolist(),
                         reinforcement=row[24:30].tolist(),delta0=row[30:36].tolist(),
                         delta1=row[36:42].tolist(),loss=row[42:45].tolist(),cap=row[45:50].tolist(),
                         price=row[50:55].tolist(),m1=int(row[55]),start=int(row[56]),
                         done0=int(row[57]),done1=int(row[58]),tradable=int(row[59]))

    def test_edges(self):
        self.assertEqual(fast.reference(fast.generate(0,31)).shape,(0,26))
        self.assertRaises(ValueError,fast.generate,-1,3)
        self.assertRaises(ValueError,fast.reference,np.zeros((2,60)))
        self.assertRaises(ValueError,fast.reference,np.zeros((2,59),dtype=np.int64))
        x=fast.generate(32,10)
        x[:,55]=0
        x[:,56]=0
        x[:,57]=0
        x[:,58]=0
        x[:,6:12]=-10**9
        x[:,30:42]=-10**9
        x[:,45:50]=10**6
        x[:,50:55]=10**9
        np.testing.assert_array_equal(fast.reference(x),scalar(x))
        x[:,55]=25
        self.assertRaises(ValueError,fast.reference,x)


def measure(n=65536,seed=old.SEED):
    start=time.perf_counter()
    x=np.asarray(list(old.scenarios(n,seed)),dtype=np.int64)
    orig=time.perf_counter()
    gold=scalar(x)
    before=time.perf_counter()
    y=fast.reference(x)
    end=time.perf_counter()
    np.testing.assert_array_equal(y,gold)
    end_check=time.perf_counter()
    fresh=fast.generate(n,seed)
    packed=time.perf_counter()
    answers=fast.reference(fresh)
    final=time.perf_counter()
    np.testing.assert_array_equal(answers,scalar(fresh))
    return dict(n=n,seed=seed,fields_per_stream=y.size,mismatches=0,
                original_generation=orig-start,scalar_seconds=before-orig,
                vector_same_inputs=end-before,new_generation=packed-end_check,
                vector_new_inputs=final-packed,reference_speedup=(before-orig)/(end-before))


if __name__=='__main__':
    print(json.dumps(measure()))
