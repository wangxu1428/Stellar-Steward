import unittest
from lab.blend18 import select,status


class ResourceChoiceTests(unittest.TestCase):
    def test_frozen_choices(self):
        inputs=dict(net=3,revenue=4)
        for k,value in [('trade',6),('food',6),('energy',8),('alloys',3)]:
            self.assertEqual(select(k,inputs,6,8),value)
        self.assertRaises(ValueError,select,'unknown',inputs,1,1)

    def test_gross_is_not_net(self):
        record=dict(inputs=dict(revenue=4),expected_revenue=5.125)
        self.assertEqual(select('influence',dict(net=2,revenue=4),7,9,record),3.125)
        self.assertRaises(ValueError,select,'influence',dict(net=2,revenue=3),7,9,record)

    def test_equal_totals_can_hide_regressions(self):
        for flags,key in [([1,0,1,1],'repaired'),([1,1,1,0],'regressed')]:
            self.assertEqual(status([{'ok':v} for v in flags])[key],1)
