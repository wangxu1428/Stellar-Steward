"""Synthetic campaign controls. These tests never start a game."""
import unittest
from pathlib import Path
from unittest.mock import patch

from . import actions19, paired18, program


def plan(controller='rule18'):
    d=dict(template='campaign',params={'controller':controller},run_id='test',
           panel=[dict(country_id=40,unique=True)])
    if controller!='native':
        d['decisions']={'test_c0':dict(policy='economic_policy',target='economic_policy_military')}
    return d


def logs():
    output=[]
    for i in range(120):
        date=program.date(i*30)
        mode,focus=(('opening','industry') if i<48 else ('shortage','balanced'))
        output.append(f'SSTWAR19|test_c0|{date}|{focus}|{mode}')
        output.append(f'SSTJOB19|test_c0|{date}|pulse|{focus}')
    return '\n'.join(output)


class Tests(unittest.TestCase):
    def test_guarded_profiles(self):
        args=dict(random='saved',baseline='0'*64,replicate=0,months=120)
        for name in ('native','rule18','gpu18'):
            program.check_job('campaign',args|dict(controller=name))
        for change in (dict(controller='sprint'),dict(random='fresh'),dict(months=119)):
            self.assertRaises(ValueError,program.check_job,'campaign',
                              args|dict(controller='rule18')|change)
        self.assertRaises(ValueError,program.check_job,'steady',args|dict(controller='gpu18'))
        run=dict(template='campaign',signature=('x',),rows={},openings={})
        self.assertRaisesRegex(ValueError,'Cannot mix',paired18.compare,
                               dict(native=run,rule18=run,gpu18=run|dict(template='decade')))

    def test_marked_native_budget_only(self):
        from work import ai_native14
        fake=('has_country_flag = '+ai_native14.FLAG+'\n')*4
        with patch.object(ai_native14,'_sources',return_value=({},[],{})),\
                patch.object(ai_native14,'_budget',return_value=fake):
            files,start=actions19.campaign_files(Path('.'),plan()['decisions'])
        self.assertIn('sstpanel_test_c0',start)
        self.assertIn('set_country_flag = sst19_managed',start)
        budget=files['common/ai_budget/zz_sst19_budget.txt']
        self.assertEqual(budget.count('has_country_flag = sst19_war has_country_flag = sst19_managed'),4)
        body=files['events/sst_manage19.txt']
        for gate in ('sstpanel_test_c0','sst19_managed','is_multiplayer = no','days_passed < 3600',
                     'is_at_war = yes','resource_stockpile_compare','country_uses_consumer_goods'):
            self.assertIn(gate,body)
        for contents in files.values():
            self.assertEqual(contents.count('{'),contents.count('}'))
            self.assertNotIn(ai_native14.FLAG,contents)
            self.assertNotIn('add_resource',contents)

    def test_count_rechecks_separately_from_changes(self):
        report=actions19.summarize(logs(),plan())[40]
        self.assertEqual(report['pulses'],120)
        self.assertEqual(report['focus_switches'],1)
        self.assertEqual(report['industry_months'],48)
        self.assertEqual(report['shortage_months'],72)
        self.assertEqual(report['reevaluations'],0)
        for wrong in (logs().replace('opening','shortage',1),logs().replace('2200.01.01','2200.02.01'),
                      logs().replace('test_c0','test_c1',1),logs().split('\n',1)[1],logs()+'\n'+logs()):
            self.assertRaises(ValueError,actions19.summarize,wrong,plan())

    def test_native_and_null_move_sizes(self):
        native=plan('native')
        line='SSTTRACE|test_c0|2200.01.03|move|100|20|1|30|'
        row=actions19.summarize(line,native)[40]
        self.assertEqual(row['move'],1)
        self.assertIsNone(row['reported_group_size_sum'])
        self.assertEqual(actions19.summarize(line+'32',native)[40]['reported_group_size_sum'],32)
        self.assertRaises(ValueError,actions19.summarize,logs(),native)
        self.assertRaises(ValueError,actions19.summarize,line+'nan',native)
        self.assertRaises(ValueError,actions19.summarize,line,native|dict(template='decade'))

    def test_terminal_flags_require_same_country_and_mode(self):
        body=('\t\tflags=\n\t\t{\n\t\t\tsstpanel_test_c0=1\n\t\t\tsst19_managed=2\n'
              '\t\t\tsst19_industry=2\n\t\t\tsst19_war=3\n\t\t}\n')
        actions19._verify_flags(body,'test_c0',True,'industry',True)
        for settings in [('test_c1',True,'industry',True),('test_c0',True,'industry',False),
                         ('test_c0',False,'balanced',False)]:
            self.assertRaises(ValueError,actions19._verify_flags,body,*settings)


if __name__=='__main__':
    unittest.main()
