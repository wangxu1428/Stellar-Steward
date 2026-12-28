"""Run directly with CuPy for actual GPU parity and a short warmed timing."""
import unittest
import numpy as np
if __package__:
    from . import fused18,warstress18,war17
else:
    import fused18,warstress18,war17


class Shape(unittest.TestCase):
    def test_bad_draws_and_layout(self):
        x=np.ones((7,16),dtype=np.float32)
        shocks=[np.ones((21,1))]*3
        for args in ((x,shocks,0),(x,shocks,True),(x,shocks,4),
                     (x[:,:-1],shocks,3),(x,shocks[:2],3),
                     (x,[shocks[0].astype('f')]*3,3)):
            with self.subTest(draws=args[-1]), self.assertRaises(ValueError):
                fused18.utility(np,*args)


def check(cp,n=1025,draws=17):
    """Use irregular dimensions, eligibility boundaries and non-contiguous shocks."""
    import time
    result=[]
    for hard in (False,True):
        x=war17.sample(cp,n,21671+int(hard),hard)[0]
        x[:3,13]=cp.asarray([.52,.985,.51])
        x[:3,4]=cp.asarray([99,100,101])
        x[:3,2]=cp.asarray([92,91,0])
        x[3,0]=1.
        x[4,12]=.95
        expanded=cp.repeat(x,draws,axis=0)
        shocks=tuple(m[::2] for m in warstress18.shock(cp,n*draws*2,21899))
        expected=warstress18.simulate(cp,expanded,shocks)['utility']
        y=fused18.utility(cp,x,shocks,draws)
        assert y.shape==expected.shape and y.dtype==cp.float64
        valid=cp.isfinite(expected)
        cp.testing.assert_array_equal(cp.isneginf(expected),cp.isneginf(y))
        cp.testing.assert_allclose(y[valid],expected[valid],rtol=1.e-12,atol=1.e-12)
        cp.testing.assert_array_equal(y.argmax(1),expected.argmax(1))
        cp.testing.assert_array_equal(y.reshape(n,draws,8).mean(1).argmax(1),
                                      expected.reshape(n,draws,8).mean(1).argmax(1))
        error=float(cp.abs(y[valid]-expected[valid]).max())
        shocks=tuple(cp.ascontiguousarray(m) for m in shocks)
        def timed(func,count):
            func()
            stream=cp.cuda.get_current_stream()
            stream.synchronize()
            start=time.perf_counter()
            for _ in range(count):
                func()
            stream.synchronize()
            return (time.perf_counter()-start)/count
        result.append(dict(hard=hard,draw_rows=n*draws,valid=int(valid.sum()),max_abs_error=error,
                           decision_mismatches=0,mask_mismatches=0,
                           vector_seconds=timed(lambda:warstress18.simulate(cp,expanded,shocks),3),
                           fused_seconds=timed(lambda:fused18.utility(cp,x,shocks,draws),20)))
    return result


if __name__=='__main__':
    import cupy
    print(check(cupy))
