import json
import unittest

from . import fleets24 as f


def sample(where=11, target=15, date='2200.01.01', ship_date='2200.01.01'):
    return f'''version="Corona Borealis v4.6.2"
date="{date}"
galactic_object=
{{
	11=
	{{
	}}
	15=
	{{
	}}
}}
country=
{{
	0=
	{{
		fleets_manager=
		{{
			owned_fleets=
			{{
				{{
					fleet=16777221
				}}
			}}
		}}
	}}
}}
fleet=
{{
	16777221=
	{{
		ship_class=shipclass_military
		ships=
		{{
			8
		}}
		movement_manager=
		{{
			coordinate=
			{{
				origin={where}
			}}
			target_coordinate=
			{{
				origin={target}
			}}
			state=move_system
		}}
	}}
}}
ships=
{{
	8=
	{{
		fleet=16777221
		construction_date=		"{ship_date}"
	}}
}}
'''


class Fleets(unittest.TestCase):
    def test_entry_requires_previous_nonlocal_target(self):
        a = f.read(sample().replace('\n','\r\n'), [0])[0]
        b = f.read(sample(15, 4294967295, '2200.02.01'), [0])[0]
        self.assertEqual(json.loads(json.dumps(a)), a)
        self.assertEqual(f.diff(a,b)['arrived'], [16777221])
        for text in (sample(target=11), sample(target=4294967295),
                     sample().replace('move_system', 'move_idle')):
            d = f.diff(f.read(text, [0])[0], b)
            self.assertFalse(d['arrived'])
            self.assertEqual(d['moved'], [16777221])
        self.assertEqual(f.diff(f.read(sample(where=4294967295), [0])[0], b)['unknown'], [16777221])

    def test_absences_and_new_builds_are_not_arrivals(self):
        a = f.read(sample(), [0])[0]
        b = f.read(sample(15, 15, '2200.02.01', '2200.01.29')
                   .replace('16777221', '33554437').replace('8', '19'), [0])[0]
        d = f.diff(a,b)
        self.assertEqual(d['built'], [19])
        self.assertEqual(d['new_fleets'], [33554437])
        self.assertEqual(d['missing'], [16777221])
        self.assertEqual(d['missing_ships'], [8])
        self.assertFalse(d['arrived'])
        b['fleets']['33554437']['ships']['19'] = '2200.01.01'
        self.assertEqual(f.diff(a,b)['new_ships_unknown'], [19])

    def test_same_endpoints_are_not_arrivals(self):
        a = f.read(sample(), [0])[0]
        b = f.read(sample(date='2200.02.01'), [0])[0]
        self.assertEqual(f.diff(a,b)['unknown'], [16777221])
        with self.assertRaises(ValueError):
            f.diff(b,a)
        with self.assertRaises(ValueError):
            f.diff(a,dict(b,country=1))
        with self.assertRaises(ValueError):
            f.read(sample().replace('fleet=16777221','fleet=9'), [0])

    def test_quiet_military_only_hooks(self):
        files = f.hooks()
        hooks = files['common/on_actions/sst_fleets24.txt']
        script = files['events/sst_fleets24.txt']
        for name in ('on_entering_system_fleet', 'on_fleet_auto_move_arrival', 'on_ship_built'):
            self.assertIn(name+' =', hooks)
        self.assertEqual(script.count('is_ship_class = shipclass_military'), 3)
        for kind in ('enter', 'auto', 'built'):
            self.assertIn('SSTFLEET24|[GetDate]|'+kind+'|', script)
        self.assertEqual(script.count('{'), script.count('}'))
        self.assertNotRegex(script, r'(?:set_|remove_|random_|every_|change_)')
