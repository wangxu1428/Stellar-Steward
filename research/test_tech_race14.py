"""Run python -B -m unittest research.test_tech_race14 from the repository."""
import json
import unittest
from pathlib import Path

if __package__:
    from .tech_race14 import Catalog, DEFAULT_GAME, race_report
else:
    from tech_race14 import Catalog, DEFAULT_GAME, race_report

ARC = 'tech_arc_emitter_2'
BASE = 'tech_arc_emitter_1'
PHASE = 'tech_disruptors_3'
MISSILE = 'tech_swarmer_missiles_1'
BATTLE = 'tech_battleships'
CAPPED = 'tech_repeatable_reduced_building_cost'
REPEAT = 'tech_repeatable_weapon_type_energy_damage'


class Race(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (Path(DEFAULT_GAME)/'common/technology').is_dir():
            raise unittest.SkipTest('Set STELLARIS_DIR to the 4.6.2 installation')
        cls.cat = Catalog()
        cls.start = cls.cat.start()
        cls.standard = race_report(cls.cat)

    def report(self, **kw):
        return race_report(self.cat, **kw)

    def test_definitions(self):
        c = self.cat
        self.assertEqual(len(c.rows),683)
        self.assertEqual(c.threshold,{0:0,1:0,2:6,3:6,4:6,5:6})
        self.assertEqual((c.options,c.previous),(3,.5))
        self.assertEqual(c.rows[BASE].alternatives,((BATTLE,'tech_stingers'),))
        self.assertEqual(c.rows[BASE].pre,(PHASE,))
        self.assertEqual(c.rows['tech_strike_craft_1'].subject('bio'),'society')
        self.assertEqual(sum(t.levels!=1 for t in c.rows.values()),26)
        self.assertEqual(sum(t.levels==5 for t in c.rows.values()),5)
        self.assertEqual(c.rows['tech_repeatable_lcluster_clue'].tier,2)

    def test_faces_by_hand(self):
        rows = self.standard['targets']
        # Physics T1: three at 1,000 and three at 1,250. T2 includes
        # disruptor I at 2,500. Cryostasis II has below-tier cost.
        p = 3*1000+3*1250 + 5*2000+2500 + 3000+5*4000
        # Engineering T2 allows a special deposit. T3 includes flak II.
        e = 3*1000+3*1250 + 1250+5*2000 + 3000+5*4000
        cases = {PHASE:(p+8000,0,19),BASE:(p+18000,e+8000,39),
                 ARC:(p+30000,e+8000,40),MISSILE:(1250,6750+2500,8),
                 'tech_swarmer_missiles_2':(1250,e+500+10000,20)}
        for key,(phys,eng,n) in cases.items():
            with self.subTest(key=key):
                bill=rows[key]['floor']
                self.assertEqual((bill['points'],bill['projects']),(phys+eng,n))
                for a,expected in [('physics',phys),('engineering',eng),('society',0)]:
                    line=bill['areas'][a]
                    self.assertEqual(line['points'],expected)
                    self.assertAlmostEqual(line['monthly'],expected/600)
                    self.assertEqual(line['projects'],sum(len(t['core'])+t['fillers'] for t in line['tiers']))
        self.assertAlmostEqual(rows[ARC]['floor']['monthly'],121250/600)
        self.assertEqual(rows[ARC]['without_betharian']['points'],122000)
        self.assertEqual(self.report(betharian=False)['targets'][ARC]['floor']['points'],122000)
        self.assertNotIn('without_betharian',rows[MISSILE])

    def test_frontier_and_purchased_start(self):
        a=self.start | {'tech_destroyers','tech_cruisers',BATTLE}
        rec=self.report(known=a)['targets'][ARC]['floor']
        self.assertEqual(rec['areas']['engineering']['points'],0)
        self.assertEqual(rec['projects'],21)
        # An isolated grant of PHASE does not prove tier four is unlocked.
        self.assertEqual(self.report(known=a|{PHASE})['targets'][ARC]['floor']['points'],63750)
        tier3={'tech_cryostasis_2','tech_basic_science_lab_3','tech_combat_computers_2',
               'tech_sensors_3','tech_lasers_4','tech_disruptors_2'}
        self.assertEqual(self.report(known=a|tier3|{PHASE})['targets'][ARC]['floor']['points'],22000)
        self.assertEqual(self.report(known=a|{ARC})['targets'][ARC]['result'],'owned')
        self.assertEqual(self.report(known=a|{ARC})['targets'][ARC]['floor']['projects'],0)
        self.assertEqual(self.report(known=[])['targets'][ARC]['result'],'blocked')

    def test_field_specific_counts(self):
        known=self.start | {'tech_mining_1','tech_space_mining_1','tech_powered_exoskeletons',
                            'tech_afterburners_1','tech_mass_drivers_2','tech_missiles_2','tech_fusion_power'}
        r=self.report(known=known)['targets']
        self.assertEqual(r[MISSILE]['floor']['points'],2500)
        self.assertTrue(r[MISSILE]['tier_open'])
        # Fusion contributes one physics T1 completion. Six engineering
        # completions contribute nothing to the physics frontier.
        self.assertEqual(r[PHASE]['floor']['points'],50250-1250)
        self.assertEqual(self.report(known=self.start|{'tech_fusion_power'})['targets'][PHASE]['floor'],
                         r[PHASE]['floor'])
        self.assertFalse(r[PHASE]['tier_open'])

    def test_hull_alternatives(self):
        r=self.report(hull='bio')['targets']
        core=r[ARC]['floor']['core']
        self.assertIn('tech_stingers',core)
        self.assertNotIn(BATTLE,core)
        self.assertIn('tech_harbingers',r[MISSILE]['floor']['core'])
        self.assertNotIn('tech_missiles_2',r[MISSILE]['floor']['core'])
        self.assertEqual(r[ARC]['floor']['areas']['engineering']['points'],0)
        self.assertEqual(r[ARC]['floor']['areas']['society']['projects'],15)
        self.assertEqual(self.report(hull='other')['targets'][ARC]['result'],'unsupported_hull')
        self.assertEqual(self.report(snapshot={'flags':['machine_empire','standard_sizes']})['hull'],'standard')
        with self.assertRaises(ValueError):
            self.report(hull='standard',snapshot={'flags':['bio_ships']})

    def test_weights_are_not_probabilities(self):
        def w(k,y,**kw):
            return self.cat.weights(k,year=y,**kw)['partial']
        self.assertEqual(w(BATTLE,50),4.5)
        self.assertEqual(w(BATTLE,51),45)
        self.assertEqual(w(BATTLE,50,previous=True),2.25)
        self.assertEqual(w(BATTLE,50,supremacy=True,neighbor=True),56.25)
        self.assertEqual(w('tech_destroyers',10),8.5)
        self.assertEqual(w('tech_destroyers',11),85)
        self.assertEqual(w('tech_cruisers',20),6.5)
        self.assertEqual(w('tech_cruisers',21),65)
        self.assertEqual(w('tech_harbingers',25,supremacy=True),487.5)
        self.assertEqual(w(BASE,12,ethic='ethic_fanatic_militarist'),60)
        self.assertEqual(w('tech_mine_betharian',25,betharian=False),0)
        self.assertEqual(w('tech_akx_worm_1',25),0)

    def test_incomplete_roster_is_not_negative_evidence(self):
        snap=dict(date='2220.01.01',flags=['standard_sizes'],researched=[BATTLE,PHASE],
                  eligible=[BASE],offered=[],tiers=dict(physics=[1,2,3,4],engineering=[1,2,3,4]))
        r=self.report(snapshot=snap,watched=[BATTLE,PHASE,BASE,ARC])
        t=r['targets']
        self.assertEqual(t[BASE]['state'],'eligible_only')
        self.assertFalse(t[BASE]['offered'])
        self.assertEqual(t[MISSILE]['state'],'unobserved')
        self.assertIsNone(t[MISSILE]['offered'])
        self.assertEqual(t[MISSILE]['result'],'ownership_unknown')
        self.assertEqual(t[MISSILE]['if_unobserved_core_missing']['points'],5000)
        self.assertEqual(t[ARC]['floor']['points'],22000)
        self.assertAlmostEqual(t[ARC]['floor']['monthly'],22000/360)
        self.assertEqual(self.report(snapshot=snap)['watch_source'],'positive_observations_only')
        self.assertEqual(self.report(snapshot=snap)['targets'][BASE]['offered'],None)

    def test_locked_frontier_is_partial_not_a_restart(self):
        r=self.report(snapshot={'tiers':{'physics':[1,2]},'researched':[]},watched=[PHASE])
        levels=r['targets'][PHASE]['floor']['areas']['physics']['tiers']
        self.assertEqual([(t['tier'],t['projects']) for t in levels],[(2,1),(3,6),(4,1)])
        self.assertIn('tech_disruptors_1',r['omitted'])
        self.assertNotIn('tech_disruptors_2',r['omitted'])

    def test_invalid_ordinary_offers(self):
        fake='tech_akx_worm_1'
        offers=[BASE,PHASE,BATTLE,'tech_stingers',fake,'tech_mine_betharian']
        snap={'flags':['standard_sizes'],'values':{'options_physics':1},'offered':offers,
              'researched':[PHASE],'tiers':{'engineering':[1,2,3],'physics':[1,2,3,4]}}
        r=self.report(snapshot=snap,watched=offers,betharian=False)
        invalid=r['invalid_ordinary_offers']
        self.assertEqual(invalid[PHASE],'already_known')
        self.assertEqual(invalid[BASE],'missing_alternative')
        self.assertEqual(invalid[BATTLE],'tier_locked')
        self.assertEqual(invalid['tech_stingers'],'requires_bio')
        self.assertEqual(invalid[fake],'zero_weight')
        self.assertEqual(invalid['tech_mine_betharian'],'no_betharian_deposit')
        self.assertIn('more_offers_than_slots:physics',r['warnings'])
        self.assertEqual(r['targets'][BASE]['state'],'invalid_ordinary_offer')

    def test_repeats(self):
        row=self.cat.rows[REPEAT]
        self.assertEqual(row.levels,-1)
        self.assertEqual(row.level_cost(3),60000)
        self.assertAlmostEqual(self.cat.weights(REPEAT,group_picked=True)['partial'],.075)
        self.assertEqual(self.cat.rows[CAPPED].level_cost(5),70000)
        with self.assertRaises(ValueError):
            self.cat.rows[CAPPED].level_cost(6)
        t=self.report(known={CAPPED:5,REPEAT:2},targets=[CAPPED,REPEAT])['targets']
        self.assertEqual(t[CAPPED]['result'],'level_cap')
        self.assertEqual(t[REPEAT]['next_level_cost'],60000)
        q=self.report(snapshot={'researched':[REPEAT],'researching':[REPEAT],
                                'offered':[REPEAT]},targets=[REPEAT])
        self.assertEqual(q['targets'][REPEAT]['result'],'repeatable_level_unknown')
        self.assertTrue(q['targets'][REPEAT]['researching'])
        self.assertNotIn(REPEAT,q['invalid_ordinary_offers'])

    def test_bad_inventory_and_dates(self):
        for bad in ([BASE,BASE],['tech_missing_vanilla'],{CAPPED:6},{BATTLE:2},{BATTLE:0}):
            with self.assertRaises(ValueError):
                self.report(known=bad)
        with self.assertRaises(ValueError):
            self.report(snapshot={'date':'2201.02.31'})
        with self.assertRaises(ValueError):
            self.report(snapshot={'researched':[BATTLE]},complete=True)
        r=self.report(snapshot={'date':'2250.01.01'},known=self.start,complete=True)
        self.assertIsNone(r['targets'][ARC]['floor']['monthly'])
        self.assertEqual(r['months'],0)
        json.dumps(r,allow_nan=False)

    def test_opening_assumptions_are_not_observations(self):
        r=self.report(snapshot={'researched':[PHASE]})
        self.assertEqual(r['known'],[PHASE])
        self.assertIn('tech_lasers_1',r['assumed_start'])
        r=self.report(known=self.start,snapshot={'researched':[]},watched=['tech_lasers_1'])
        self.assertIn('opening_inventory_conflict:tech_lasers_1',r['warnings'])
        r=self.report(hull='bio',snapshot={'researched':[]},watched=['tech_weavers'])
        self.assertNotIn('tech_weavers',r['assumed_start'])

    def test_lab_record_roundtrip(self):
        from lab.test_progress import frame, parse
        flags=['standard_sizes','researching_any']+[a+'_tier_'+str(i) for i in range(1,5)
                                                       for a in ('physics','engineering','society')]
        snap=parse(frame('2230.1.1',values={'options_physics':3},
            observed={'researched':[BATTLE,PHASE],'offered':[BASE],'eligible':[BASE],
                      'researching':['tech_combat_computers_2'],'flags':flags}))[0]
        result=self.report(snapshot=snap)
        self.assertEqual(result['watch_source'],'installed_lab_progress')
        self.assertEqual(result['months'],240)
        self.assertEqual(result['targets'][BASE]['state'],'offered')
        self.assertEqual(result['targets'][BASE]['floor']['points'],10000)
        self.assertEqual(result['checks']['tech_combat_computers_2']['state'],'researching')
        self.assertNotIn('tech_combat_computers_2',result['known'])


if __name__=='__main__':
    unittest.main()
