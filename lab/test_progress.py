"""Replay synthetic progress frames. No profile, save, game or network needed."""
import re
import unittest

if __package__:
    from . import progress as pg
else:
    import progress as pg


def frame(date='2200.1.1',tag='run',values=None,observed=None):
    """Render each actual generated log statement using supplied fixture values."""
    values=values or {}
    observed=observed or {}
    readings={pg._loc(k):values.get(k,0) for k in pg._VALUES}
    for code,keys in pg._MASKS.items():
        reading=1<<len(keys)
        for j,key in enumerate(keys):
            if key in observed.get(code[0],()):reading|=1<<j
        readings[pg._loc(code)]=reading
    header=f'[00:00:01][effect_impl.cpp:22746]: [{date}] Log effect, file: events/sstlab_events.txt line: 138. '
    rows=[]
    for line in re.findall(r'log = "([^"]+)"',pg.progress_effect(tag)):
        rendered=re.sub(r'\[This\.(\w+)\]',lambda m:str(readings[m[1]]),line)
        rows.append(header+rendered.replace('[GetDate]',date))
    return rows


def parse(lines):
    return pg.parse_progress_series('\n'.join(lines),'run')


class ProgressTests(unittest.TestCase):
    def test_generation_contains_only_guarded_observations(self):
        base=pg.progress_files()
        self.assertEqual(len(base),2)
        files=pg.progress_files('run')
        self.assertEqual(len(files),4)
        text='\n'.join(files.values())+'\n'+pg.progress_effect('run')
        for name,body in files.items():
            self.assertEqual(body.count('{'),body.count('}'),name)
            self.assertTrue(name.startswith(('common/','events/')))
        self.assertNotRegex(text,r'\b(?:set_\w+|add_(?:resource|modifier|technology)|give_\w+|'
                                 r'create_\w+|every_\w+|random_\w+|clear_\w+|remove_\w+|'
                                 r'spawn_\w+|change_\w+|option|replace_path)\s*=')
        self.assertIn('has_country_flag = sstlab_policy',text)
        self.assertIn('has_country_flag = sstlab_observed',pg.progress_effect('run'))
        events=files['events/sstlab_progress.txt']
        self.assertEqual(events.count('has_country_flag = sstlab_observed'),len(pg._ACTIONS))
        self.assertEqual(events.count('is_multiplayer = no'),len(pg._ACTIONS))
        self.assertEqual(events.count('is_ironman = no'),len(pg._ACTIONS))
        self.assertIn('last_increased_tech = tech_arc_emitter_2',events)
        self.assertIn('on_ship_built =',files['common/on_actions/sstlab_progress.txt'])
        self.assertIn('on_building_complete =',files['common/on_actions/sstlab_progress.txt'])
        self.assertEqual(len(set(map(pg._loc,pg._FIELDS))),len(pg._FIELDS))
        for group,(name,keys) in pg._FILTERS.items():
            self.assertEqual(len(keys),len(set(keys)),group)
            for key in keys:
                self.assertIn(name+' = '+key+' add =',text)

    def test_research_is_not_eligibility_or_an_offer(self):
        selected={'researched':['tech_battleships','tech_repeatable_weapon_type_energy_damage'],
                  'researching':['tech_repeatable_weapon_type_energy_damage'],
                  'offered':['tech_arc_emitter_2'],'eligible':['tech_battleships','tech_stingers'],
                  'flags':['policy_active','researching_any','physics_tier_3'],
                  'traditions':['tr_virtuality_5','tr_supremacy_finish'],
                  'policies':['economic_policy_military'],
                  'edicts':['shield_gases'],'perks':['ap_defender_of_the_galaxy']}
        r=parse(frame(values={'num_researched_techs':80},observed=selected))[0]
        self.assertEqual(r['date'],'2200.01.01')
        self.assertEqual(r['values']['num_researched_techs'],80)
        self.assertTrue(r['policy_active'] and r['researching_any'])
        self.assertEqual(r['tiers']['physics'],[3])
        self.assertIsNone(r['tech_fraction'])
        for group,watched in selected.items():
            self.assertCountEqual(r[group],watched)
        other=parse(frame(observed={'flags':['researching_any']}))[0]
        self.assertTrue(other['researching_any'])
        self.assertEqual(other['researching'],[])
        self.assertFalse(other['policy_active'])

    def test_yard_counts_exclude_pending_and_stage_zero(self):
        r=parse(frame(values={'shipyard':3,'shipyard_including_construction':20,
                             'orbital_ring_shipyard':1,'mega_shipyard_0':2,'mega_shipyard_1':1,
                             'mega_shipyard_2':2,'mega_shipyard_3':1,'mega_shipyard_restored':1,
                             'num_buildings':40,'buildings_in_construction':2,'num_districts':19}))[0]
        self.assertEqual((r['shipyard_modules'],r['mega_shipyard_base_slots'],r['base_shipyard_slots']),(4,65,69))
        self.assertEqual(r['values']['num_buildings'],40)
        self.assertIsNone(r['values']['buildings_in_construction'])
        legacy=[row.replace('BEGIN|2200.1.1|2','BEGIN|2200.1.1|1').replace('|NA','|2')
                for row in frame()]
        self.assertEqual(parse(legacy)[0]['values']['buildings_in_construction'],2)
        self.assertNotIn('type = any in_construction = yes',' '.join(pg.progress_files().values()))
        self.assertEqual(r['values']['num_districts'],19)

    def test_action_timing_and_tag_isolation(self):
        pending=['SST_PROGRESS|run|ACTION|2200.02.11|tech_increased|tech_cruisers',
                 'SST_PROGRESS|run|ACTION|2200.02.11|ship_built|battleship',
                 'SST_PROGRESS|run|ACTION|2200.02.11|ship_built|battleship',
                 'SST_PROGRESS|run|ACTION|2200.12.29|building_complete|other',
                 'SST_PROGRESS|run|ACTION|2201.1.1|colonized|any']
        series=parse(frame()+frame(tag='run_other')+pending+frame('2201.1.1')+frame('2202.1.1'))
        self.assertEqual([len(r['events']) for r in series],[0,5,0])
        self.assertEqual(series[1]['event_counts']['ship_built'],2)
        self.assertEqual(series[1]['events'][0]['subject'],'tech_cruisers')
        self.assertEqual(series[1]['events'][0]['date'],'2200.02.11')
        self.assertEqual(parse(frame(tag='run_other')),[])
        self.assertEqual(parse([]),[])

    def test_complete_bitset_roundtrip(self):
        selected={group:list(checks) for group,checks in pg._GROUPS.items()}
        r=parse(frame(observed=selected))[0]
        for group,keys in selected.items():
            self.assertEqual(r[group],keys)

    def test_refuse_ambiguous_or_partial_observations(self):
        lines=frame()
        mask=next(i for i,line in enumerate(lines) if '|MASK|' in line)
        for raw in ['-1','0.5','NaN','inf','?','[This.GetX]','']:
            broken=lines.copy()
            broken[1]=broken[1].rsplit('|',1)[0]+'|'+raw
            with self.assertRaises(pg.ProgressError):parse(broken)
        for bad in [lines[1:],lines[:-1],lines[:mask]+lines[mask+1:],lines[:1]+lines[2:],
                    lines[:mask]+[lines[mask].rsplit('|',1)[0]+'|0']+lines[mask+1:],
                    lines[:mask]+lines[mask-1:],lines+lines,lines+frame('2199.1.1'),
                    lines+['SST_PROGRESS|run|ACTION|2200.12.31|colonized|any'],
                    lines+['SST_PROGRESS|run|ACTION|2200.12.30|ship_built|tech_cruisers'],
                    lines+['SST_PROGRESS|run|ACTION|2200.12.30|bad|other'],
                    lines[:-1]+[lines[-1].replace('[2200.1.1]','[2200.1.2]')],
                    ['extra '+lines[0]]+lines[1:]]:
            with self.assertRaises(pg.ProgressError):parse(bad)
        for tag in ('','bad|tag','\n','x"','a'*97,2):
            with self.assertRaises(pg.ProgressError):pg.progress_effect(tag)
            with self.assertRaises(pg.ProgressError):pg.progress_files(tag)
            with self.assertRaises(pg.ProgressError):pg.parse_progress_series('',tag)


if __name__=='__main__':
    unittest.main()
