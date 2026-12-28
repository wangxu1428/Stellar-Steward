import unittest
from . import bills16 as b
from .program import date
from .test_reconcile import sample


def timeline():
    return [dict(date=date(t),days_passed=t,counts=dict(constructing_mining_station=0,
                constructor=1,colonies_with_d_decrepit_dwellings=1),signals=[],stock=dict(
                minerals=500,energy=500,alloys=500),net={}) for t in range(121)]


class ChargeTests(unittest.TestCase):
    def test_station_needs_price_action_and_count_once(self):
        rows=timeline()
        prices={'mining_station':dict(resource='minerals',base=100,with_space_miner_only=75)}
        action=dict(action='ship_order',detail='constructing_mining_station')
        check=lambda: b.match(rows,[sample(),sample(30)],prices)
        for r in rows[5:]:
            r['stock']['minerals']=425
        self.assertEqual(check(),[])
        rows[5]['signals']=[action]
        self.assertEqual(check(),[])
        rows[5]['counts']['constructing_mining_station']=1
        self.assertEqual(b.keyed(check()),{'2200.01.01':{'minerals':75}})
        rows[5]['signals'].append(action)
        self.assertEqual(check(),[])
        rows[5]['signals'].pop()
        rows[5]['stock']['minerals']=400
        self.assertEqual(check(),[])

    def test_day_one_uses_pulse_and_requires_confirmed_removal(self):
        rows=timeline()
        for r in rows:
            r['stock']['energy']=200
        spec={'d_decrepit_dwellings':dict(resource='energy',base=300,days=120)}
        check=lambda:b.match(rows,[sample(),sample(30)],spec)
        self.assertEqual(check(),[])
        rows[120]['signals']=[dict(action='blocker_cleared',detail='any')]
        self.assertEqual(check(),[])
        rows[120]['counts']['colonies_with_d_decrepit_dwellings']=0
        self.assertEqual(check()[0]['cost'],300)
        self.assertEqual(check()[0]['completion'],'2200.05.01')
        self.assertEqual(check()[0]['evidence'],'timed_completion')

    def test_shadow_does_not_rewrite_baseline(self):
        frame=sample(net=12)
        prior={'schedule':{'2200.01.01':{'minerals':75}}}
        sealed=b.shadow(frame,prior,'test')
        self.assertEqual(sealed['deltas'],{'minerals':-63})
        self.assertEqual(frame['resources']['minerals']['net'],12)
        self.assertEqual(b.shadow(sample(30),prior,'test')['deltas'],{})

    def test_prior_cannot_be_a_path_or_fresh_randomness(self):
        with self.assertRaises(ValueError):
            b.prior(None,'../bad',{})
        with self.assertRaises(ValueError):
            b.prior(None,'test',{'random':'fresh'})
