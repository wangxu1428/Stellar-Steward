import copy
from pathlib import Path
import unittest

from . import accept40


class Receipt(unittest.TestCase):
    def test_incomplete_or_stale_receipt(self):
        source=Path(accept40.atlas40.__file__).parent
        rows=[dict(gap=g,stress=bool(h),seed=407000+10*i+h,runs=4096,
                   months=240*4096,checks=4096*5*len(range(0,240,g)),
                   max_error=0,mismatches=0)
              for i,g in enumerate((6,22,21,1,5,11,12,13,60)) for h in range(2)]
        data=dict(results=rows,device="test A100",sha256={
            k:accept40.sha(source/k) for k in ('oracle40.py','dynamic28.py')})
        self.assertEqual(accept40.gpu_check(data)['runs'],73728)
        for key,val in (("seed",-1),("checks",0),("max_error",1),("mismatches",1)):
            bad=copy.deepcopy(data)
            bad["results"][0][key]=val
            with self.assertRaises(ValueError):
                accept40.gpu_check(bad)
        with self.assertRaises(ValueError):
            accept40.gpu_check(dict(data,results=rows[1:]+rows[1:2]))
        with self.assertRaises(ValueError):
            accept40.gpu_check(dict(data,sha256=dict(data['sha256'],**{'dynamic28.py':'stale'})))
