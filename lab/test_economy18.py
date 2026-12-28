import unittest
from unittest.mock import patch
from . import program, economy18


class TrialTests(unittest.TestCase):
    def test_bounded(self):
        p=dict(months=120,replicate=0,baseline='a'*64,controller='rule18',random='saved')
        program.check_job('decade',p)
        for k,v in [('months',12),('random','fresh'),('controller','passive')]:
            self.assertRaises(ValueError,program.check_job,'decade',dict(p,**{k:v}))
        self.assertRaises(ValueError,program.check_job,'joint',p)

    def test_balance_and_limits(self):
        x=[40,30,80,.25,8,6]
        self.assertTrue(economy18.choose(x,'rule18'))
        self.assertFalse(economy18.choose([40,39,*x[2:]],'rule18'))
        self.assertRaises(ValueError,economy18.choose,x,'unknown')

    def test_inventory_does_not_mask_long_term_shortage(self):
        # Ample stores can cover two years but run out over ten.
        x=[45,40,210,.25,9,6]
        self.assertTrue(economy18.choose(x,'rule18'))
        self.assertFalse(economy18.choose(x,'gpu18'))
        self.assertTrue(economy18.choose([45,23,*x[2:]],'gpu18'))

    def test_compile_gates_and_limits(self):
        row=dict(country_id=3,unique=True)
        state=dict(row,stock={'consumer_goods':100},net={'alloys':5},
                   income={'consumer_goods':40,'alloys':9},expenses={'consumer_goods':21})
        current={3:('economic_policy','economic_policy_balanced')}
        with patch.object(economy18,'current',return_value=current),patch.object(
                economy18,'snapshot',return_value={'countries':[state]}):
            effect,rows=economy18.compile_trial('test',None,[row],'rule18')
            self.assertIn('can_set_policy =',effect)
            self.assertIn('can_change_policy =',effect)
            self.assertIn('has_country_flag = sstpanel_test_c0',effect)
            self.assertIn('cooldown = yes',effect)
            self.assertEqual(rows['test_c0']['target'],'economic_policy_military')
            current[3]=('economic_policy','economic_policy_military')
            effect,rows=economy18.compile_trial('test',None,[row],'gpu18')
            self.assertIn('|keep',effect)
            self.assertNotIn('set_policy =',effect)
            current[3]=('economic_policy','economic_policy_civilian')
            self.assertRaises(ValueError,economy18.compile_trial,'test',None,[row],'rule18')
