"""Native staffing script and synthetic telemetry tests."""
import unittest

from . import staff19


class StaffingTests(unittest.TestCase):
    def test_only_tagged_single_player_rechecks(self):
        for focus in ('industry','balanced'):
            body=staff19.effect('trial_c2',focus)
            for check in ('is_multiplayer = no','is_ironman = no','is_country_type = default',
                          'has_country_flag = sst19_managed','has_country_flag = sstpanel_trial_c2',
                          'every_owned_colony = {','days = 89','num_assigned_jobs = { job = civilian',
                          'free_housing <= 0','free_jobs > 0','SSTJOB19|trial_c2|[GetDate]|pulse|'+focus):
                self.assertIn(check,body)
            self.assertEqual(body.count('{'),body.count('}'))
            self.assertEqual(body.count('check_planet_employment = yes'),1)
            self.assertLess(body.index('|before|'),body.index('check_planet_employment'))
            self.assertLess(body.index('check_planet_employment'),body.index('|after|'))
            self.assertEqual('has_available_jobs = foundry' in body,focus=='industry')
            self.assertEqual('NOT = { has_country_flag = sst19_industry }' in body,focus=='balanced')
            for bad in ('resettle','add_resource','kill_pop','create_pop','change_job','add_modifier'):
                self.assertNotIn(bad,body)

    def test_no_native_arm_and_no_input_injection(self):
        for key,focus in [('bad }_c0','industry'),('trial_c0','native'),('','balanced'),
                          ('test_c1','industry\nbad')]:
            self.assertRaises(ValueError,staff19.effect,key,focus)

    def test_jobs_can_only_be_restored(self):
        files=staff19.automation_files()
        self.assertEqual(len(files),3)
        body=files['common/colony_automation_exceptions/sstjob19.txt']
        self.assertEqual(body.count('has_country_flag = sst19_managed'),6)
        self.assertEqual(body.count('has_country_flag = sst19_industry'),1)
        self.assertEqual(body.count('amount = 1'),12)
        self.assertNotIn('amount = -',body)
        self.assertEqual(body.count('has_forbidden_jobs = '),12)
        self.assertEqual(body.count('can_work_specific_job = '),12)
        for text in files.values():
            self.assertEqual(text.count('{'),text.count('}'))

    def test_recheck_is_not_reassignment(self):
        expected={'lab_c0':{'2200.01.01':'industry'}}
        prefix='SSTJOB19|lab_c0|2200.01.01|'
        def report(*lines):
            return staff19.summarize('\n'.join(prefix+s for s in lines),expected)['lab_c0']
        pulse='pulse|industry'
        before='before|8|4|2|-1'
        after='after|8|4|3|-1'
        r=report(pulse,before,after,before,'after|5|1|2|-1')
        self.assertEqual(r,dict(pulses=1,reevaluations=2,changed=1,free_jobs_delta=-3,idle_delta=-3))
        for bad in [(),(pulse,pulse),(pulse,before),(pulse,after),(before,after),
                    (pulse,before,'after|nan|1|1|1'),('pulse|balanced',)]:
            self.assertRaises(ValueError,report,*bad)
        self.assertRaises(ValueError,staff19.summarize,prefix+pulse,{})


if __name__=='__main__':
    unittest.main()
