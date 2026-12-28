"""Synthetic acceptance and rejection tests for decadal paired profiles."""
import unittest
from copy import deepcopy

from . import paired18 as p


class PairedTests(unittest.TestCase):
    def test_actions_after_measurement_are_not_confirmation(self):
        open_mark='SSTLAB|1|r|OPEN|2200.01.01\n'
        decisions={'r_c0':dict(target='military',before='balanced')}
        switch='SSTECON|r_c0|2200.01.01|military|'
        for phase in ('locked','unconfirmed','blocked'):
            self.assertEqual(p._markers(open_mark+switch+phase,'r',decisions),{'r_c0':phase})
        for text in (switch+'locked',open_mark,open_mark+switch+'keep',
                     open_mark+switch+'locked\n'+switch+'locked',
                     open_mark+switch.replace('military','other')+'locked',
                     open_mark+switch.replace('2200','2201')+'locked'):
            self.assertRaises(ValueError,p._markers,text,'r',decisions)
        decisions['r_c0']['target']='balanced'
        self.assertEqual(p._markers(open_mark+switch.replace('military','balanced')+'keep',
                                    'r',decisions),{'r_c0':'keep'})

    def test_pairing_requires_every_arm_and_identical_starts(self):
        base=dict(signature=('save',0,'exe','4.6.2'),openings={7:{'a':1}},
                  rows={7:dict(controller='native',outcome='native',**dict.fromkeys(p.DELTA_FIELDS,2))})
        arms={key:deepcopy(base) for key in p.PROFILES}
        for name,arm in arms.items():
            arm['rows'][7]['controller']=name
        arms['rule18']['rows'][7]['num_pops']=4
        self.assertEqual(p.compare(arms)['rows'][1]['delta_num_pops'],2)
        self.assertRaises(ValueError,p.compare,{k:v for k,v in arms.items() if k!='gpu18'})
        for field,wrong in (('signature',('save',0,'other','4.6.2')),('openings',{7:{'a':2}}),
                            ('rows',{})):
            other=deepcopy(arms)
            other['gpu18'][field]=wrong
            self.assertRaises(ValueError,p.compare,other)

    def test_sum_excludes_initial_includes_final(self):
        rates=dict(alloys=1,consumer_goods=2)
        first=dict(country_id=0,origin='origin_a',colonies=1,budget_residuals={},
                   net=dict.fromkeys(rates,100),stock=dict.fromkeys(rates,0),tech_count=7)
        end=first|dict(net=rates,tech_count=11,tech_levels=12,jobs={'civilian':50},
                       buildings={},districts={},num_pops=50,assignment_gap=0,
                       military_power=3,used_naval_capacity=1,military_ships=1,empire_size=50)
        frames=[dict(date=p.program.date(i*30),days_passed=i*30,meta={'colonies':1},
                     resources={k:dict(stock=0,net=v,revenue=v+5,expenses=5)
                                for k,v in (rates if i else first['net']).items()}) for i in range(121)]
        result=p._metrics(frames,first,end)
        self.assertEqual((result['alloys_net_sum'],result['consumer_goods_net_sum']),(120,240))
        self.assertEqual(result['tech_gained'],4)
        self.assertRaises(ValueError,p._metrics,frames[:-1],first,end)
        self.assertRaises(ValueError,p._metrics,frames,first,end|dict(country_id=2))
        frames[-1]['resources']['alloys']['stock']=3
        self.assertRaises(ValueError,p._metrics,frames,first,end)
        observed=p._metrics(frames,first,end,separate_close=True)
        self.assertEqual(observed['post_pulse_changes'],{'alloys':-3})
        self.assertFalse(observed['stock_matches_next_day'])
        self.assertEqual(observed['alloys_stock'],3)
        frames[-1]['resources']['alloys']['net']=8
        self.assertRaises(ValueError,p._metrics,frames,first,end,separate_close=True)


if __name__=='__main__':
    unittest.main()
