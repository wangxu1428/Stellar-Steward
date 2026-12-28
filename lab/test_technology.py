"""Anonymous replay of generated observer scripts. No profile or save required."""
import copy
import json
import os
from pathlib import Path
import re
from types import SimpleNamespace
import unittest

if __package__:
    from . import technology as tech
else:
    import technology as tech


def _table():
    keys=['null_void_beam','tech_arc_emitter_1','tech_arc_emitter_2','tech_repeatable_test']
    keys+=['tech_example_'+str(j) for j in range(19)]
    return {k:SimpleNamespace(area='physics',bio_area='society' if i==2 else 'physics',
        tier=i%5+1,cost=1000 if i else None,levels=-1 if i==3 else 1,
        step=5000 if i==3 else 0,start=i==0) for i,k in enumerate(keys)}


def _frame(files,spec,*,date='2240.1.1',flags=(),values=None,**groups):
    """Build anonymous values, then interpolate actual generated log calls."""
    metrics={'cal_pos':1125,'cal_neg':-125,'num_researched_techs':len(groups.get('researched',[])),
             'tech_costs_scale_milli':1000,'days_passed':14400,**(values or {})}
    def bits(keys,yes):
        return 2**len(keys)+sum(2**i for i,k in enumerate(keys) if k in yes)
    numbers=[]
    for i in range(0,len(spec['roster']),10):
        for group in ('researched','offered','researching','eligible'):
            numbers.append(bits(spec['roster'][i:i+10],groups.get(group,())))
    for i in range(0,len(spec['flags']),10):
        numbers.append(bits(spec['flags'][i:i+10],flags))
    numbers.extend(metrics.get(k,0) for k in spec['counters'])
    code=files['common/scripted_loc/sstlab_technology.txt']
    locs=re.findall(r'(\w+) value = value:ssttc_value_(\d+)',code)
    assert len(locs)==len(numbers)==len(dict(locs))
    vals={loc:str(numbers[int(i)])+'.00' for loc,i in locs}
    header=f'[00:00:01][effect_impl.cpp:22746]: [{date}] Log effect, file: events/sstlab_technology.txt line: 14. '
    head=files[tech._EVENT].split('id = ssttech.2')[0]
    lines=[]
    for row in re.findall(r'log = "([^"]+)"',head):
        row=re.sub(r'\[This\.(\w+)\]',lambda m:vals[m[1]],row)
        lines.append(header+row.replace('[GetDate]',date))
    return lines


class Observation(unittest.TestCase):
    def setUp(self):
        self.files,self.spec=tech._generate('run',_table())
        self.spec=json.loads(json.dumps(self.spec))
        self.rows=_frame(self.files,self.spec)

    def parse(self,lines):
        return tech.parse_technology('\n'.join(lines),'run',self.spec)

    def test_metadata_and_read_only_effects(self):
        spec=self.spec
        self.assertEqual(spec['summary']['count'],23)
        self.assertEqual(spec['summary']['area_swaps'],1)
        self.assertEqual(spec['summary']['unknown_cost'],1)
        self.assertEqual(spec['summary']['repeatable'],1)
        self.assertEqual(len(self.files),4)
        script='\n'.join(self.files.values())
        self.assertEqual(script.count('has_country_flag = sstlab_observed'),2)
        self.assertEqual(script.count('hide_window = yes'),2)
        self.assertIn('has_country_flag = sstlab_observed',tech.technology_effect('run'))
        self.assertIn('id = ssttech.1',tech.technology_effect('run'))
        self.assertIn('on_tech_increased',script)
        self.assertIn('modifier:physics_tech_cost_mult',script)
        self.assertIn('modifier:country_physics_tech_research_speed',script)
        self.assertNotRegex(script,r'\b(?:set_variable|set_country_flag|add_resource|add_tech_option|'
                                    r'give_technology|set_research|on_monthly_pulse_country)\b')
        for name in ('has_technology','has_tech_option','is_researching_technology',
                     'can_research_technology','last_increased_tech'):
            self.assertEqual(re.findall(r'\b'+name+r' = (\w+)',script),spec['roster'])
        self.assertEqual(len(self.rows),spec['overhead']['checkpoint_lines'])

    def test_distinct_hand_and_current_research(self):
        a,b='tech_arc_emitter_1','tech_arc_emitter_2'
        rows=_frame(self.files,self.spec,flags=['bio_ships','researching_any','physics_tier_3','supremacy'],
                    researched=['null_void_beam','tech_repeatable_test'],
                    offered=[b],eligible=[a,b],researching=['tech_repeatable_test'],
                    values={'options_society':1,'physics_research_milli':240123,
                            'all_technology_research_speed_milli':-75,'num_researched_techs':55})
        r,=self.parse(rows)
        self.assertEqual(r['watched'],self.spec['roster'])
        self.assertEqual(r['researched'],['null_void_beam','tech_repeatable_test'])
        self.assertEqual(r['offered'],[b])
        self.assertEqual(r['researching'],['tech_repeatable_test'])
        self.assertEqual(r['eligible'],[a,b])
        self.assertEqual(r['native_minus_distinct'],53)
        self.assertEqual(r['distinct_start_ids'],1)
        self.assertEqual(r['distinct_repeatable_ids'],1)
        self.assertEqual(r['missing_cost_ids'],['null_void_beam'])
        self.assertEqual(r['distinct_base_cost'],1000)
        self.assertEqual(r['observed_options']['society'],1)
        self.assertEqual(r['values']['all_technology_research_speed_milli'],-75)
        self.assertEqual(r['values']['physics_research_milli'],240123)
        self.assertEqual(r['tiers']['physics'],[3])
        self.assertIn('native_count_differs_from_distinct_researched_ids',r['warnings'])
        self.assertIsNone(r['tech_fraction'])

    def test_all_masks_and_final_partial_chunk(self):
        rows=_frame(self.files,self.spec,**{k:self.spec['roster'] for k in tech._STATUS})
        self.assertIn('2047.00|2047.00|2047.00|2047.00',rows[1])
        self.assertIn('15.00|15.00|15.00|15.00',rows[3])
        rec,=self.parse(rows)
        for k in tech._STATUS:
            self.assertEqual(rec[k],self.spec['roster'])

    def test_events_and_tail(self):
        up='SST_TECH|1|run|UP|2240.5.5|tech_repeatable_test'
        after='SST_TECH|1|run|UP|2241.1.1|other'
        a,b=self.parse(self.rows+[up,up,up.rsplit('|',1)[0]+'|other']+
                       _frame(self.files,self.spec,date='2241.1.1')+[after])
        self.assertEqual(a['events'],[])
        self.assertEqual(b['event_counts'],{'tech_increased':3})
        self.assertEqual(b['events'][1]['subject'],'tech_repeatable_test')
        self.assertEqual(b['after_checkpoint'][0]['subject'],'other')
        self.assertIn('unrecognized_technology_increase',b['warnings'])
        self.assertEqual(b['researched'],[])

    def test_strict_stream(self):
        rows=self.rows
        bad=[rows[:-1],rows[1:],rows[:2]+rows[3:],rows[:1]+[rows[1]]+rows[1:],rows+rows,
             [x.replace('|1024.00','|0') for x in rows],
             [x.replace('|1024.00','|1024.25') for x in rows],
             [x.replace('|-125.00','|0') for x in rows],
             [x.replace('|run|','|other|') for x in rows],
             [x.replace('END|2240.1.1','END|2240.2.1') for x in rows],
             rows+['SST_TECH|1|run|UP|2239.1.1|other'],
             rows+['SST_TECH|1|run|UP|2241.1.1|tech_not_in_roster']]
        for i,changed in enumerate(bad):
            with self.subTest(i=i):
                self.assertRaises(tech.TechnologyError,self.parse,changed)
        self.assertEqual(self.parse(['unrelated line']),[])

    def test_sourced_intermediate_mask_gap_is_quarantined(self):
        # Native ref01 missed one interior ten-ID line. Keep both bookends,
        # don't invent false bits, and never accept a shifted channel.
        def native(date):
            return [line.replace('line: 14.',f'line: {i}.')
                    for i,line in enumerate(_frame(self.files,self.spec,date=date,
                        offered=[self.spec['roster'][0],self.spec['roster'][11]]),9)]
        a,b,d=map(native,('2234.1.1','2235.1.1','2236.1.1'))
        partial=b[:2]+b[3:]
        def inspect(lines):
            return tech.parse_technology('\n'.join(lines),'run',self.spec,allow_partial=True)
        self.assertRaises(tech.TechnologyError,self.parse,a+partial+d)
        start,gap,end=inspect(a+partial+d)
        self.assertTrue(start['complete'] and end['complete'])
        self.assertFalse(gap['complete'])
        self.assertEqual(gap['missing_ids'],self.spec['roster'][10:20])
        self.assertEqual(gap['missing_mask_offset'],10)
        self.assertNotIn('offered',gap)
        observed=gap['partial_observations']
        self.assertEqual(observed['offered'],[self.spec['roster'][0]])
        self.assertTrue(set(gap['missing_ids']).isdisjoint(observed['watched']))
        for bad in (partial+d,a+partial,a+b[:1]+b[2:]+d,a+b[:3]+b[4:]+d,
                    a+b[:2]+b[4:]+d,a+b[:5]+b[6:]+d,a+partial[:2]+b[3:4]+partial[2:]+d,
                    a+[x.replace('line: 12.','line: 11.') for x in partial]+d,
                    a+[x.replace('|M|20|','|M|21|') for x in partial]+d,
                    a+[x.replace('|1024.00','|0') for x in partial]+d):
            with self.assertRaises(tech.TechnologyError):
                inspect(bad)

    def test_roster_and_tag_guards(self):
        table=_table()
        table['bad value }']=table['null_void_beam']
        self.assertRaises(tech.TechnologyError,tech._generate,'run',table)
        self.assertRaises(tech.TechnologyError,tech.technology_effect,'run"')
        spec=copy.deepcopy(self.spec)
        spec['metadata'][3][3]=15
        self.assertRaises(tech.TechnologyError,tech.parse_technology,'\n'.join(self.rows),'run',spec)
        other=_table()
        other['tech_new']=other['null_void_beam']
        _,spec=tech._generate('run',other)
        self.assertRaises(tech.TechnologyError,tech.parse_technology,'\n'.join(self.rows),'run',spec)

    def test_installed_roster_and_race(self):
        root=Path(os.environ.get('STELLARIS_DIR','D:/steam/steamapps/common/Stellaris'))
        if not (root/'launcher-settings.json').is_file():
            self.skipTest('Local 4.6.2 installation required for roster check')
        from research.tech_race14 import Catalog,race_report
        cat=Catalog(root)
        files,spec=tech.technology_files('run',root)
        self.assertEqual(spec['roster'],sorted(cat.rows))
        self.assertEqual(spec['summary']['count'],683)
        self.assertEqual(spec['summary']['unknown_cost'],15)
        self.assertEqual(spec['overhead']['checkpoint_lines'],80)
        self.assertEqual(spec['overhead']['tech_checks'],2732)
        ids=cat.start()|{'tech_disruptors_3','tech_battleships','tech_arc_emitter_1'}
        key='tech_arc_emitter_2'
        f=['standard_sizes']+[a+'_tier_'+str(i) for a in tech._AREAS for i in range(1,5)]
        rows=_frame(files,spec,researched=ids,eligible=[key],flags=f)
        rows+=_frame(files,spec,date='2241.1.1',researched=ids,eligible=[key],offered=[key],flags=f,
                     values={'options_physics':1})
        first,last=tech.parse_technology('\n'.join(rows),'run',spec)
        a=race_report(cat,snapshot=first)
        b=race_report(cat,snapshot=last)
        self.assertEqual(a['targets'][key]['state'],'eligible_only')
        self.assertEqual(b['targets'][key]['state'],'offered')
        self.assertEqual(b['targets'][key]['floor']['points'],12000)
        self.assertEqual(b['unmonitored'],[])
        self.assertEqual(b['watch_source'],'snapshot')
        self.assertEqual(b['months'],108)


if __name__=='__main__':
    unittest.main()
