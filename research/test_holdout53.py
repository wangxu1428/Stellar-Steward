import unittest
import torch
from .holdout53 import project, explain, report, counterexamples


class Forecast(unittest.TestCase):
    def test_trend_and_bounds(self):
        past=torch.tensor([[0,4,6,13],[10,12,12,13],[-2,-4,-9,-12]],device='cuda')
        opening=torch.tensor([0,0,25],device='cuda')
        steps=torch.tensor([1,3],device='cuda')
        self.assertEqual(project(past,opening,steps,True).tolist(),[[15,45],[13,39],[11,0]])
        self.assertEqual(project(past,opening,steps,False).tolist(),[[13,39],[13,39],[13,0]])

    def test_diagnostic_not_an_input(self):
        data=dict(years=[1],keys=['x','y'],horizons=[1],rows=[
            [2220,[[0,0,0,0,0,300000],[0,0,0,0,0,600000]]]])
        before=report(data)
        actual=explain(data,[[300000,0]])
        self.assertEqual(actual['large_forecast_error']['total'],2)
        self.assertEqual(actual['forecast_large_not_reconciled']['total'],1)
        self.assertEqual(actual['forecast_large_reconciled']['total'],1)
        cases=counterexamples(data,[[300000,0]])
        self.assertEqual([(x['resource'],x['category']) for x in cases],[('y','ledger'),('x','flow')])
        self.assertEqual(cases[0]['unexplained'],6)
        self.assertEqual(before,report(data))
        with self.assertRaises(ValueError):
            explain(data,[[1]])

    def test_bad_history(self):
        with self.assertRaises(ValueError):
            project(torch.zeros(2,3),torch.zeros(2),torch.ones(2),True)
