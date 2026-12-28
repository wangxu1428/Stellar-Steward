import unittest
from . import tournament18 as t


class MatchTests(unittest.TestCase):
    def test_prefix(self):
        self.assertEqual(t.tags('dec18'),t.paired18.PROFILES)
        for bad in ('../', 'A', 'x'*40):
            self.assertRaises(ValueError,t.tags,bad)

    def test_first_month(self):
        a=[dict(date=i,x=1) for i in range(121)]
        b=[row.copy() for row in a]
        self.assertIsNone(t.first_difference(a,b))
        self.assertRaises(ValueError,t.first_difference,a,b[:-1])
        b[70]['x']=3
        self.assertEqual(t.first_difference(a,b),70)
        b[40]['date']=10
        self.assertRaises(ValueError,t.first_difference,a,b)
