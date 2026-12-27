"""Tests of formula boundaries and raw definitions, independent of running games."""
from pathlib import Path
import os
import unittest

if __package__:
    from . import contingency as ct
else:
    import contingency as ct


class ProjectionTests(unittest.TestCase):
    def test_thresholds_are_strict(self):
        for level,quantity in [(0,1),(3,1),(4,2),(5,2),(6,3)]:
            result=ct.project(dict(big=2,small=3),dict(big=10,small=8),2,[3,5],difficulty=level)
            self.assertEqual(result['per_hub'],dict(big=14,small=14))
            self.assertEqual(result['reinforcement_fleets'],quantity)
            self.assertEqual(result['per_dispatch']['big'],2*quantity)
            self.assertEqual(result['four_dispatches']['small'],12*quantity)

    def test_malformed_definitions(self):
        for source in ('a = {', 'a = {}\na = {}'):
            with self.assertRaises(ValueError):ct._block(source,'a')
        for count in (0,-1,1.5,True):
            with self.assertRaises(ValueError):ct.project(dict(big=1,small=count),dict(big=1,small=2),2,[3,5])
        with self.assertRaises(ValueError):ct._delay('{ id=crisis.3 days=5 } { id=crisis.3 days=12 }',3)
        with self.assertRaises(ValueError):ct._intervals('',2051)
        with self.assertRaises(ValueError):ct._formation('while = { count=10 }')


class Vanilla462Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # This is a 4.6.2 data contract. Missing or changed data may not count as a pass.
        root=Path(os.environ.get('STELLARIS_ROOT','D:/steam/steamapps/common/Stellaris'))
        cls.data=ct.inspect_game(root)

    def test_delays_and_gate(self):
        s=self.data['schedule']
        self.assertEqual(s['natural_draw_to_warning'],[200,800])
        self.assertEqual(s['warning_to_signal'],[1400,0])
        self.assertEqual(s['warning_to_dispatch'],[1450,10])
        self.assertEqual(s['hub_offsets'],[[0,0],[50,10],[100,10],[150,10]])
        self.assertEqual(s['reinforcement'],{'2':[1300,200],'3':[1400,200],'4':[1500,200],'5':[1600,200]})
        self.assertEqual(s['army'],{'2':[1600,200],'3':[1300,200],'4':[1000,200],'5':[700,200]})
        self.assertEqual((s['gate_above_ships'],s['gate_above_armies'],s['retry']),(2000,140,[300,0]))
        self.assertFalse(s['arrival_rechecks_bombardment'])
        self.assertEqual((s['ordinary_devastation'],s['final_devastation']),(50,50))

    def test_formation_and_ga(self):
        d=self.data
        self.assertEqual(d['guard'],dict(big=16,small=35))
        self.assertEqual(d['mobile'],dict(big=5,small=10))
        self.assertEqual(d['waves_per_hub'],2)
        self.assertEqual(d['ga']['four_hubs'],dict(big=104,small=220))
        self.assertEqual(d['ga']['reinforcement_fleets'],3)
        self.assertEqual(d['ga']['per_dispatch'],dict(big=15,small=30))
        self.assertEqual(d['ai_empire_bonus_scale'],3)
        self.assertEqual(set(d['ga_npc'].values()),{.5})
        self.assertEqual(d['ship_ghost_signal']['5'],dict(ship_fire_rate_mult=-.5,ship_tracking_add=-5))

    def test_mobile_and_final_are_distinct(self):
        for name,hull,defense in [('NAME_Euthanizer',2000,9360),('NAME_Sterilizer',800,3120)]:
            stats=self.data['designs'][name]
            self.assertNotIn('TITAN_LASER',stats['components'])
            self.assertEqual((stats['hull'],stats['armor'],stats['shield']),(hull,defense,defense))
            self.assertEqual((stats['armor_hardening'],stats['shield_hardening']),(.16,.16))
        self.assertEqual(self.data['final_cores'],dict(NAME_AI_Core=4,NAME_AI_Final_Core=1))
        final=self.data['final_components']
        self.assertEqual((final['TITAN_LASER'],final['AI_STRIKE_CRAFT'],final['ENERGY_LANCE_1']),(12,48,20))
        core=self.data['designs']['NAME_AI_Final_Core']
        self.assertEqual((core['hull'],core['armor'],core['armor_hardening']),(140000,23500,.4))
        titan=self.data['weapons']['TITAN_LASER']
        self.assertEqual((titan['range'],titan['collateral_damage'],titan['collateral_range']),(250,500,40))
        arc=self.data['weapons']['ARC_EMITTER_2']
        self.assertEqual((arc['range'],arc['shield_penetration'],arc['armor_penetration']),(150,1,1))


if __name__=='__main__':
    unittest.main()
