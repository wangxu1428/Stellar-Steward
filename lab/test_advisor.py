"""No engine, player profile, installed game or builder side effects required."""
import copy
import json
import re
import unittest

if __package__:
    from . import advisor as a
else:
    import advisor as a


def sample(legacy=False):
    """Synthetic generated pages. Only the main calculation and close are safe."""
    pages=['namespace = sstew']
    effects=[]
    for n,names in a.FIELDS.items():
        if legacy and n not in a._REQUIRED:
            continue
        variables=['sst_'+k for k in names.split()]+['sst_extra']
        calc=' '.join('set_variable = { which = '+k+' value = 1 }' for k in variables)
        close=' '.join('clear_variable = '+k for k in variables)
        effects.append('sst_joint_calc_'+str(n)+' = { '+calc+' }')
        effects.append('sst_joint_calc_8'+str(n)+' = { '+close+' }')
        pages.append(f'''country_event = {{
            id = sstew.{n}
            is_triggered_only = yes
            trigger = {{ is_ai = no }}
            immediate = {{ sst_joint_calc_{n} = yes }}
            option = {{ name = sst_unsafe hidden_effect = {{ create_ship_design = forbidden }} }}
            option = {{ name = sst_close hidden_effect = {{ sst_joint_calc_8{n} = yes }} }}
        }}''')
    return '\n'.join(pages),'\n'.join(effects)


def logs(files,date='2200.1.1'):
    header='[00:00:01][effect_impl.cpp:22746]: ['+date+'] Log effect, file: events/sstadv_events.txt line: 14. '
    lines=[]
    for raw in re.findall(r'log = "([^"]+)"',files['events/sstadv_events.txt']):
        if '|ERROR|' in raw:
            continue
        raw=re.sub(r'\[Root\.sst_\w+\]','1.00',raw.replace('[GetDate]',date))
        lines.append(header+raw)
    return '\n'.join(lines)


class AdvisorTests(unittest.TestCase):
    def test_check_hand_requires_matching_live_options(self):
        roster=['a','b','c','d']
        spec=dict(roster=roster,metadata=[['physics','physics',1,100,1],
            ['engineering','society',1,100,1],['physics','physics',1,100,1],
            ['physics','physics',2,100,-1]])
        science=dict(complete=True,flags=['bio_ships'],offered=roster,researching=['a'],researched=['d'])
        page={'hc'+area+k:v for area,vs in zip('pse',[(2,3,40,4,31),(1,2,20,0,0),(0,0,0,0,0)])
              for k,v in zip(('count','id','score','alt','next'),vs)}
        self.assertEqual(a.check_hand({'1401':page},science,spec),dict(p=['c','d'],s=['b'],e=[]))
        for change in [dict(hcpid=1),dict(hcpalt=3),dict(hcscount=0),dict(hcescore=1),dict(hcpnext=50)]:
            self.assertRaises(a.AdvisorError,a.check_hand,{'1401':page|change},science,spec)
        for change in [dict(flags=[]),dict(complete=False),dict(offered=['a','c','d'])]:
            self.assertRaises(a.AdvisorError,a.check_hand,{'1401':page},science|change,spec)

    def setUp(self):
        self.events,self.effects=sample()
        self.files,self.spec=a._build(self.events,self.effects,'run')
        self.text=logs(self.files)
        self.spec=json.loads(json.dumps(self.spec))

    def parse(self,s):
        return a.parse_advisor_series(s,'run',self.spec)

    def test_copy_only_safe_calls(self):
        self.assertEqual(list(self.files),['events/sstadv_events.txt'])
        self.assertEqual(a.advisor_effect(),'country_event = { id = sstadv.1 }')
        script=self.files['events/sstadv_events.txt']
        self.assertIn('hide_window = yes',script)
        for gate in ('is_multiplayer = no','is_ironman = no','has_country_flag = sstlab_observed',
                     'is_ai = no','is_country_type = default'):
            self.assertEqual(script.count(gate),2)
        self.assertNotIn('create_ship_design',script)
        self.assertNotIn('option =',script)
        self.assertNotIn('country_event = { id = sstew',script)
        self.assertIn('sst_joint_calc_1001 = yes',script)
        self.assertIn('sst_joint_calc_81001 = yes',script)
        self.assertEqual(script.count('is_variable_set = sst_extra'),2*len(a.FIELDS))
        self.assertEqual(self.spec['clears']['1001'],10)
        self.assertEqual(self.spec['missing'],[])

    def test_series(self):
        frames=self.parse(self.text+'\nother\n'+logs(self.files,'2201.1.1'))
        self.assertEqual([x['date'] for x in frames],['2200.01.01','2201.01.01'])
        self.assertEqual(frames[0]['pages']['1001']['hztry'],1)
        self.assertTrue(frames[1]['clean'])
        self.assertEqual(self.parse(self.text.replace('|jpaid|1.00','|jpaid|1.25'))[0]['pages']['701']['jpaid'],1.25)

    def test_legacy(self):
        files,spec=a._build(*sample(True),'run')
        row,=a.parse_advisor_series(logs(files),'run',spec)
        self.assertEqual(row['missing'],[1001,1101,1201,1401,1601,1301])
        self.assertEqual(list(map(int,row['pages'])),[701,901,921,922,923])
        self.assertRaises(a.AdvisorError,self.parse,logs(files))

    def test_incomplete_or_unknown(self):
        for token in ('999999999999999999','123456789012345.01','1.000000000001'):
            self.assertRaises(a.AdvisorError,self.parse,self.text.replace('|jact|1.00','|jact|'+token))
        rows=self.text.splitlines()
        for sample_text in ('',self.text+'\n'+self.text,'\n'.join(rows[:-1]),'\n'.join(rows[1:]),
                    '\n'.join(rows[:2]+rows[1:]),'\n'.join(r for r in rows if '|CLEAN|701|' not in r),
                    self.text.replace('|hztry|1.00','|hztry|NaN'),
                    self.text.replace('|hztry|1.00','|hztry|[Root.sst_hztry]'),
                    self.text.replace('|hztry|1.00','|hztry|0.25'),
                    self.text.replace('|hztry|1.00','|hzunknown|0'),
                    self.text.replace('|CLEAN|1001|10','|CLEAN|1001|9'),
                    self.text.replace('|run|','|foreign|',1),
                    self.text.replace('|VALUE|','|ERROR|',1),
                    self.text.replace('|CLEAN|','|ERROR|',1),
                    self.text.replace('|END|2200.1.1','|END|2200.2.1'),
                    self.text.replace(self.spec['digest'],'bad')):
            with self.subTest(length=len(sample_text)):
                self.assertRaises(a.AdvisorError,self.parse,sample_text)

    def test_reject_bad_effects_and_incomplete_cleanup(self):
        marker='set_variable = { which = sst_hztry value = 1 }'
        bad=['remove_country_flag = forbidden','clear_variable = ssw_plan_mode',
             'set_variable = { which = ssw_plan_mode value = 2 }',
             'sst_joint_calc_1001 = yes','sst_joint_calc_99999 = yes',
             'if = { limit = { always = yes } add_resource = { alloys = 1 } }',
             'while = { limit = { always = yes } '+marker+' }']
        for item in bad:
            with self.subTest(item=item):
                self.assertRaises(a.AdvisorError,a._build,self.events,
                                  self.effects.replace(marker,marker+' '+item,1),'run')
        for altered in (self.effects.replace('clear_variable = sst_extra','',1),
                        self.effects.replace('clear_variable = sst_extra','country_event = { id = sstew.701 }',1),
                        self.effects.replace('clear_variable = sst_extra','clear_variable = ssw_x',1),
                        self.effects+'{',self.effects+'#'):
            self.assertRaises(a.AdvisorError,a._build,self.events,altered,'run')

    def test_no_ambiguous_event_or_option(self):
        for altered in (self.events+self.events,self.events.replace('sstew.701','sstew.1'),
                        self.events.replace('country_event','carrier_event',1),
                        self.events.replace('sst_unsafe','sst_close',1),
                        self.events.replace('is_ai = no','is_ai = yes',1),
                        self.events.replace('name = sst_close','name = sst_close trigger = { always = yes }',1)):
            self.assertRaises(a.AdvisorError,a._build,altered,self.effects,'run')
        self.assertRaises(a.AdvisorError,a._build,self.events,self.effects,'tag"')

    def test_sibling_calls_and_depth(self):
        extra='\nsst_joint_calc_0 = { root = { if = { limit = { always = yes } change_variable = { which = sst_extra value = 1 } } } }'
        events=self.events.replace('sst_joint_calc_701 = yes','sst_joint_calc_0 = yes sst_joint_calc_701 = yes')
        _,spec=a._build(events,self.effects+extra,'run')
        self.assertEqual(spec['depth']['701'],1)
        fx=self.effects.replace('sst_joint_calc_701 = {','sst_joint_calc_701 = { sst_joint_calc_0 = yes')
        _,spec=a._build(self.events,fx+extra,'run')
        self.assertEqual(spec['depth']['701'],2)

    def test_simulator_comparison(self):
        frame,=self.parse(self.text)
        expected={int(p):dict(vals,extra=123) for p,vals in frame['pages'].items()}
        check=a.compare_advisor(frame,expected,self.spec)
        self.assertTrue(check['matched'])
        self.assertEqual(check['compared'],82)
        expected[701]['jpaid']+=.005
        expected[1001]['hzrole']=2
        diff=a.compare_advisor(frame,expected,self.spec,abs_tol=.01)
        self.assertEqual([d['field'] for d in diff['deltas']],['hzrole'])
        self.assertFalse(diff['matched'])
        del expected[921]['rtfirst']
        self.assertRaises(a.AdvisorError,a.compare_advisor,frame,expected,self.spec)
        broken=copy.deepcopy(self.spec)
        broken['fields']['1101'].pop()
        self.assertRaises(a.AdvisorError,a.parse_advisor_series,self.text,'run',broken)


if __name__=='__main__':
    unittest.main()
