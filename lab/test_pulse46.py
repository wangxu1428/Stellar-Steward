import unittest

from .program import date
from .pulse46 import intervals,measure,paired


def lines():
    yield f'{date(29)} Day 0.001'
    for i in range(30,60):
        for j in range(10):
            yield f'{date(i-1 if j<9 else i)} Micro '+('0.201' if i==31 and j==4 else '0.001')
        yield f'{date(i)} Day '+('0.210' if i==31 else '0.010')
        yield f'{date(i)} Week 1.5'


class Pulse(unittest.TestCase):
    def test_align(self):
        result=measure(lines(),{'autosave_2200.02.01.sav'},date(30),date(60))
        m,=result
        self.assertTrue(m['saved'])
        self.assertEqual(m['day2'],210)
        self.assertEqual(m['ordinary'],10)
        self.assertEqual(m['parts2'][4],201)
        self.assertEqual(m['total'],500)
        self.assertEqual(paired(result,result)[0]['day2'],0)

    def test_no_silent_repair(self):
        raw=list(lines())
        for broken in (raw[:1]+raw[2:],raw+raw,raw[:1]+['2200.01.30 Micro .090']+raw[2:],
                       raw[:1]+['2200.01.29 Micro .001']+raw[2:]):
            with self.assertRaises(ValueError):
                list(intervals(broken))
        with self.assertRaises(ValueError):
            measure(raw[:-13],{},date(30),date(60))
        with self.assertRaises(ValueError):
            paired([dict(month=date(30))],[dict(month=date(60))])
