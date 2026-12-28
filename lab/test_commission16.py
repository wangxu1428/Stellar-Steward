import unittest
from . import commission16 as c
from .test_reconcile import sample


class CommissionTests(unittest.TestCase):
    def output(self,dates,events):
        definitions='d_minerals_2 = {\n produces = { minerals = 2 }\n}'
        traits='trait_ruler_space_miner = {\n station_gatherers_produces_mult = 0.10\n}'
        return c.production([dict(date=d,deposit='d_minerals_2') for d in dates],
                            0,360,1,definitions,traits,events)

    def test_completion_requires_order_history_and_single_deposit(self):
        day='2200.09.22'
        self.assertEqual(self.output([day],[day])[0]['minerals'],2.2)
        self.assertFalse(self.output([day],[]))
        self.assertFalse(self.output([day,day],[day]))
        self.assertFalse(self.output([day],[day,day]))
        for other in ['2200.01.01','2200.09.01','2201.01.02']:
            self.assertFalse(self.output([other],[other]))

    def test_commission_adds_once_without_permanent_double_count(self):
        plan=dict(run_id='verify',prior=dict(schedule={'2200.09.01':dict(minerals=75)}),
                  commission=dict(output=self.output(['2200.09.22'],['2200.09.22'])))
        now=c.forecast(sample(240,net=20),plan)
        self.assertEqual(now['deltas'],{'minerals':-52.8})
        self.assertEqual(c.forecast(sample(270,net=22.2),plan)['deltas'],{})
