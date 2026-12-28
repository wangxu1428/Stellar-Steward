import unittest
import numpy as np
from . import invest25 as lab
from research import invest25 as inv


class Investments(unittest.TestCase):
    def test_break_even_and_zero(self):
        def build(h):
            return {(r,a): (score,pay) for r,a,score,pay in inv.rank(h,'peace')}
        self.assertNotIn(('lab','build'),build(112))
        self.assertEqual(build(113)['lab','build'],(16,112))
        self.assertNotIn(('forge','build'),build(24))
        self.assertNotIn(('lab','cross'),build(27))
        self.assertEqual(build(28)['lab','cross'],(24,27))
        self.assertEqual(inv.rank(240,'industry')[0][0],'forge')

    def test_every_month_and_mask(self):
        for i,mode in enumerate(inv.RATES):
            expected=[]
            for begin,end,order in inv.calendar(mode):
                self.assertEqual(begin,len(expected)*30)
                expected.extend([order]*((end-begin)//30))
            self.assertEqual(len(expected),240)
            months=np.arange(240,0,-1)
            for j in range(len(inv.OPTIONS)+1):
                allowed=np.ones((240,len(inv.OPTIONS)),bool)
                allowed[:,:j]=False
                picks,_=inv.batch(np,months,np.full(240,i),allowed)
                for m,order in enumerate(expected):
                    self.assertEqual(order,[(r,a) for r,a,*_ in inv.rank(240-m,mode)])
                    self.assertEqual(picks[m],next((inv.OPTIONS.index(x) for x in order
                                                    if inv.OPTIONS.index(x)>=j),-1))

    def test_private_effects(self):
        effects=lab.effects()
        self.assertNotIn('trigger:num_pops',effects)
        for cheat in ('move_pop','add_building','add_resource','give_technology'):
            self.assertNotIn(cheat,effects)
        for r in inv.JOBS:
            self.assertIn('NOT = { '+lab.SPARE+' }',lab.candidate(r,'cross'))
        self.assertIn('free_building_slots > 0',lab.candidate('lab','build'))
        self.assertIn('has_country_flag = sst19_managed',lab.automation())

    def test_reject_missing_duplicate_and_late(self):
        dates={'k':{'2219.12.01':'balanced'}}
        ok='SSTINV25|k|2219.12.01|hold'
        self.assertEqual(lab.receipts(ok,dates)['k']['2219.12.01'][0],'hold')
        for line in ('',ok+'\n'+ok,ok.replace('hold','sst25_lab_build'),ok.replace('k','z')):
            with self.assertRaises(ValueError):
                lab.receipts(line,dates)
