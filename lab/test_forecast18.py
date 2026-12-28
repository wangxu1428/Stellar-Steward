"""Adversarial monthly inputs only. No private game data is needed."""
from copy import deepcopy
import itertools
import unittest

from . import forecast18, drift17, reconcile
from .test_reconcile import sample


class HistoricForecastTests(unittest.TestCase):
    def frames(self,net,*,tag='empire'):
        rows=[]
        for i,n in enumerate(net):
            frame=sample(30*i)
            frame['run_id']=tag
            frame['resources']['energy'].update(revenue=n+20,expenses=20,net=n)
            rows.append(frame)
        return rows

    def forecast(self,rows,deltas=None):
        base=reconcile.freeze_prediction(rows[-1],run_id='empire',deltas=deltas)
        return forecast18.forecast(rows,base)

    def test_all_direction_combinations(self):
        for moves in itertools.product((-3,-1,0,1,3),repeat=3):
            net=list(itertools.accumulate(moves,initial=-1))
            expected=min(moves) if min(moves)>0 else max(moves) if max(moves)<0 else 0
            with self.subTest(moves=moves):
                self.assertEqual(forecast18.correction([dict(net=x) for x in net]),expected)

    def test_increasing_upkeep_after_flat_month(self):
        # Two successive, separate construction bills can look like a trend.
        h=[dict(revenue=40,expenses=v,net=40-v) for v in (10,10,11,13)]
        self.assertEqual(drift17.correction(h),-1)
        self.assertEqual(forecast18.correction(h),0)

    def test_gross_flows_must_not_override_flat_net(self):
        h=[dict(revenue=20+x,expenses=5+x,net=15) for x in (0,1,3,7)]
        self.assertEqual(forecast18.correction(h),0)
        for h in ([],[dict(net=True)],[dict(net=float('inf'))]):
            with self.assertRaises(ValueError):
                forecast18.correction(h)

    def test_partial_month_warmup_and_one_off_projection(self):
        rows=self.frames([0,2,3,7])
        for i in range(1,4):
            self.assertEqual(self.forecast(rows[:i])['deltas'],{})
        partial=[dict(sample(7,source='start'),run_id='empire'),*rows[1:]]
        self.assertEqual(self.forecast(partial)['deltas'],{})
        self.assertEqual(self.forecast(rows,{'energy':-93,'food':-3})['deltas'],
                         {'energy':-92,'food':-3})
        with self.assertRaises(ValueError):
            self.forecast([rows[0],*rows[2:]])

    def test_no_cross_country_or_future_frame(self):
        rows=self.frames([4,3,0,-2,10000])
        history=rows[:4]
        clone=deepcopy(history)
        base=reconcile.freeze_prediction(history[-1],run_id='empire')
        saved=deepcopy(base)
        p=forecast18.forecast(history,base)
        self.assertEqual(p['expected']['energy'],-3)
        self.assertEqual(history,clone)
        self.assertEqual(base,saved)
        rows[-1]['resources']['energy']['net']=-50000
        self.assertEqual(forecast18.forecast(rows[:-1],base),p)
        with self.assertRaises(ValueError):
            forecast18.forecast(rows,base)
        mixed=[dict(history[0],run_id='other'),*history[1:]]
        with self.assertRaises(ValueError):
            forecast18.forecast(mixed,base)
        base['expected']['energy']=9
        with self.assertRaises(ValueError):
            forecast18.forecast(history,base)
