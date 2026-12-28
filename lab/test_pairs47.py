import unittest
from .pairs47 import summarize


class PairsTests(unittest.TestCase):
    def setUp(self):
        self.data = ['pair,month,A_day1_us,B_day1_us,A_day2_us,B_day2_us,A_month_us,B_month_us']
        for pair in range(1,4):
            for month in range(23):
                self.data.append(f'{pair},{2220 + month//12}.{month%12 + 1:02d}.01,'
                                 f'{10 + month},20,15,22,300,310')

    def test_signed_and_ties(self):
        self.assertEqual(summarize(self.data), [69, 36, 1, -7, -690])

    def test_reject_bad_measurements(self):
        for bad in [self.data[1], self.data[-1].replace('300','2'),
                    self.data[-1].replace('.11.', '.12.'), self.data[-1]+',0']:
            with self.assertRaises(ValueError):
                summarize(self.data[:-1]+[bad])
        self.assertRaises(ValueError, summarize, self.data[:-1])
