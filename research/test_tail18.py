import unittest
import numpy as np
from research import tail18


class PairedShocks(unittest.TestCase):
    def test_fixed_streams(self):
        a=tail18.run(np,64,16,20)
        b=tail18.run(np,64,16,20)
        self.assertEqual(a['policies'],b['policies'])
        self.assertEqual(a['paths'],2560)
        self.assertEqual(a['policies']['three']['changed'],0)
        for metric in a['policies'].values():
            self.assertLessEqual(metric['low_decile'],metric['mean'])
            self.assertLessEqual(metric['changed'],64)

    def test_incomplete(self):
        self.assertRaises(ValueError,tail18.run,np,30,16,20)
