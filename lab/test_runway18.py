import unittest
from . import runway18 as m


class CashFlowTests(unittest.TestCase):
    def test_boundary_and_joint_shortage(self):
        self.assertEqual(m.runway([20,20,0],[[0,0,0]],[10,10,0]),(2,['alloys','energy']))
        self.assertEqual(m.runway([20,20,0],[[3,0,0]],[10,10,0]),(2,['alloys','energy']))
        self.assertEqual(m.runway([20,20,0],[[4,0,0]],[10,10,0]),(2,['energy']))
        self.assertEqual(m.runway([0,0,0],[[10,10,0]],[10,10,0]),(24,[]))

    def test_stock_path_not_added_to_net(self):
        rows=[dict(resources={k:dict(stock=240-i,net=0) for k in m.KEYS}) for i in range(121)]
        profile=m.evaluate(rows)['medium']
        self.assertEqual(profile['end']['lower_median'],10)
        self.assertEqual(profile['end']['net_only'],12)
        self.assertEqual(len(profile['checks']),6)
        self.assertTrue(all(row['median']==row['conditional'] for row in profile['checks']))

    def test_changing_future_does_not_change_opening_estimate(self):
        rows=[dict(resources={k:dict(stock=300,net=0) for k in m.KEYS}) for i in range(121)]
        record=m.evaluate(rows)['medium']['checks'][0]
        rows[40]['resources']['alloys']['stock']=1
        changed=m.evaluate(rows)['medium']['checks'][0]
        self.assertEqual(record['median'],changed['median'])
        self.assertEqual(changed['conditional'],3)
        self.assertNotEqual(record['conditional'],changed['conditional'])

    def test_incomplete_or_invalid(self):
        self.assertRaises(ValueError,m.paths,[])
        self.assertRaises(ValueError,m.evaluate,[])
        self.assertRaises(ValueError,m.runway,[1,1,1],[[1,2,3]],[1,float('nan'),1])
