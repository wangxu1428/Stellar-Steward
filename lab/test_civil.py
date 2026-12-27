"""Synthetic native log probes. No user profiles, network or process access."""
import json
import re
import unittest

from lab import civil


def mask(name, checked):
    keys = civil._MASKS[name]
    assert set(checked) <= set(keys)
    return (1 << len(keys)) + sum(1 << i for i, k in enumerate(keys) if k in checked)


def frame(stamp='2200.1.1', tag='synthetic', *, actual=(), deficit=(), states=(),
          risks=(), situations=()):
    """Render actual generated log placeholders for the selected branches."""
    body = civil.civil_files(tag)['events/sstlab_civil.txt']
    messages = re.findall(r'log = "([^"]+)"', body)
    header = f'[13:45:48][effect_impl.cpp:22746]: [{stamp}] Log effect, file: events/sstlab_civil.txt line: 7. '
    output = []
    def emit(op, values, index=0):
        row = [m for m in messages if m.split('|')[2] == op][index]
        names = {civil._loc(k): str(v) for k, v in values.items()}
        rendered = re.sub(r'\[This\.(\w+)\]', lambda m: names[m[1]], row)
        output.append(header + rendered.replace('[GetDate]', stamp))
    def planet(body):
        default = dict(stability=15.625, pop_amount=1900, free_amenities=-700,
                       num_unemployed=225, garrison_strength=233.125)
        return default | body | dict(flags=mask('flags', body.get('flags', ('controller_is_owner',))))
    emit('BEGIN', dict(actual=mask('actual', actual), deficit=mask('deficit', deficit),
                       states=mask('states', states), risks=len(risks)+1, situations=len(situations)+1))
    for risk in risks:
        emit('RISK', planet(risk))
        v = risk.get('estimate')
        emit('ESTIMATE', dict(estimate=v), int(v is None))
    for k, approach, progress, speed, target in situations:
        vals = dict(progress=progress, speed=speed)
        vals[k] = mask(k, (approach,) if isinstance(approach, str) else approach)
        emit('SITUATION', vals, civil._TYPES.index(k))
        emit('TARGET', planet(target) if target is not None else {}, int(target is None))
    emit('END', {})
    assert all(a != b for a, b in zip(output, output[1:]))
    return '\n'.join(output)


def read(text):
    return civil.parse_civil(text, 'synthetic')


class Civil(unittest.TestCase):
    def test_read_only_scoped_generation(self):
        files = civil.civil_files('control_1')
        self.assertEqual(len(files), 4)
        for path, source in files.items():
            self.assertTrue(path.startswith(('common/', 'events/')))
            self.assertEqual(source.count('{'), source.count('}'))
            self.assertNotRegex(source, r'\b(?:set_\w*|clear_\w+|remove_\w+|random_\w+|'
                                        r'add_(?:resource|modifier|technology)|change_\w+)\s*=')
            self.assertNotRegex(source, r'(?i)\b(?:getname|getid|getcoordinates|event_target|save_event_target_as)\b')
        self.assertIn('on_monthly_pulse_country', files['common/on_actions/sstlab_civil.txt'])
        body = files['events/sstlab_civil.txt']
        values = files['common/script_values/sstlab_civil.txt']
        self.assertIn('has_country_flag = sstlab_observed', body)
        self.assertIn('is_multiplayer = no', body)
        self.assertIn('is_ironman = no', body)
        self.assertNotIn('is_ai', body)
        self.assertIn('has_actual_deficit = { RESOURCE = consumer_goods }', values)
        self.assertIn('has_deficit = food', values)
        self.assertIn('trigger:situation_monthly_progress', values)
        self.assertEqual(values.count('value:potential_revolt_situation_monthly_progress_estimation'), 1)
        self.assertNotIn('ALTERED_STABILITY', values)
        self.assertNotIn('ESTIMATE', body.split('every_situation =', 1)[1])
        self.assertIn('planet_stability < @stabilitylevel2', body)
        self.assertIn('pop_amount >= 1000', body)
        self.assertIn('has_active_event = { unrest.55 }', body)
        self.assertIn('exists = target.owner', body)
        for tag in ('', ' x', 'a"|b', 'a\nb', 'a|b', None):
            with self.assertRaises(ValueError):
                civil.civil_files(tag)

    def test_distinct_deficits_and_consecutive_months(self):
        text = frame(actual=('food', 'energy'), deficit=('minerals', 'food'))
        text += '\nprivate irrelevant chatter\n' + frame('2200.02.01', deficit=('food',))
        a, b = read(text)
        self.assertEqual(a['date'], '2200.01.01')
        self.assertTrue(a['actual_deficit']['energy'])
        self.assertFalse(a['deficit']['energy'])
        self.assertTrue(a['deficit']['minerals'])
        self.assertFalse(a['actual_deficit']['minerals'])
        self.assertTrue(b['deficit']['food'])
        self.assertFalse(b['actual_deficit']['food'])
        self.assertEqual(a['risks'], [])
        self.assertEqual(b['situations'], [])
        self.assertNotIn('private', json.dumps([a, b]))
        self.assertNotIn('synthetic', json.dumps([a, b]))
        self.assertEqual(civil.parse_civil(text, 'different'), [])

    def test_identical_carriers_remain_anonymous_distinct_readings(self):
        risk = dict(estimate=0.375, flags=('controller_is_owner', 'unrest_timer'))
        text = frame(risks=[risk, risk, {'estimate': -0.25}, {'estimate': 0},
                            {'flags': ('owner_change', 'recent_attempt', 'is_ship')},
                            {'estimate': '?', 'free_amenities': '?'}])
        rows = read(text)[0]['risks']
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[0], rows[1])
        self.assertTrue(rows[0]['unrest_timer'])
        self.assertEqual(rows[0]['stability'], 15.625)
        self.assertEqual(rows[0]['pop_amount'], 1900)
        self.assertEqual(rows[0]['garrison_strength'], 233.125)
        self.assertEqual(rows[0]['free_amenities'], -700)
        self.assertEqual(rows[0]['num_unemployed'], 225)
        self.assertEqual([r['positive_pressure'] for r in rows], [True, True, False, False, None, None])
        self.assertTrue(rows[4]['owner_change'] and rows[4]['is_ship'])
        self.assertEqual(rows[4]['estimate_status'], 'inapplicable')
        self.assertEqual(rows[5]['estimate_status'], 'unknown')
        self.assertIsNone(rows[5]['free_amenities'])
        for row in rows:
            self.assertFalse(set(row) & {'id', 'name', 'position', 'country', 'system'})

    def test_all_approaches_and_native_progress(self):
        for k, options in civil._APPROACHES.items():
            for option in options:
                with self.subTest(k=k, option=option):
                    result = read(frame(states=(k + '_revolt',), risks=({'stability':33},),
                                        situations=[(k, option, 66.875, -1.25, {'stability': 42})]))[0]
                    self.assertTrue(result[k + '_revolt'])
                    s = result['situations'][0]
                    self.assertEqual(s['approach'], option)
                    self.assertEqual(s['progress'], 66.875)
                    self.assertEqual(s['monthly_progress'], -1.25)
                    self.assertEqual(s['target']['stability'], 42)
                    self.assertNotIn('estimate', s['target'])
                    self.assertIsNone(result['risks'][0]['estimate'])

    def test_missing_target_or_unknown_readings(self):
        text = frame(states=('ideological_revolt',), situations=[('ideological', (), 0, '?', None)])
        row = read(text)[0]['situations'][0]
        self.assertEqual(row['progress'], 0)
        self.assertEqual(set(row['unknown']), {'approach','monthly_progress','target'})
        self.assertIsNone(row['target'])
        self.assertIsNone(row['monthly_progress'])

    def test_impossible_pressure_is_rejected(self):
        for row in ({'stability': 40}, {'pop_amount': 0}):
            with self.assertRaises(civil.CivilError):
                read(frame(risks=[row]))
        self.assertTrue(read(frame(risks=[{'stability': 65,
                                           'flags': ('unrest_timer',)}]))[0]['risks'][0]['unrest_timer'])
        with self.assertRaises(civil.CivilError):
            read(frame('2200.13.01'))
        for change in ({'stability':25}, {'pop_amount':999}, {'flags':()},
                       {'flags':('owner_change','controller_is_owner')},
                       {'flags':('ground_combat','controller_is_owner')},
                       {'flags':('bombardment','controller_is_owner')}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                read(frame(risks=[change | {'estimate': 0.5}]))
        with self.assertRaises(ValueError):
            read(frame(states=('recent_rebellion',), risks=[{'estimate': 1}]))
        with self.assertRaises(ValueError):
            read(frame(states=('planetary_revolt',), risks=[{'estimate': 1}],
                       situations=[('planetary', (), 50, 2, {})]))

    def test_interrupted_inconsistent_or_untrusted(self):
        text = frame(risks=[{'estimate': 1}])
        a, b, c, d = text.splitlines()
        s = frame(states=('planetary_revolt',), situations=[('planetary', (), 50, 2, {})])
        for broken in (a, b, '\n'.join((a,d)), '\n'.join((a,b,d)), '\n'.join((a,c,b,d)),
                       text.replace('ESTIMATE|1', 'ESTIMATE|nan'), text.replace('ESTIMATE|1', 'ESTIMATE|[This.GetName]'),
                       text.replace('BEGIN|2200.1.1', 'BEGIN|2201.1.1'),
                       text.replace('|1|16|16|16|', '|1|0|16|16|'),
                       text.replace('|15.625|', '|115.625|'),
                       text + '\n' + text, text + '\n' + frame('2200.3.1'),
                       frame(states=('planetary_revolt',)),
                       frame(situations=[('planetary', (), 0, 0, None)]),
                       frame(states=('planetary_revolt',), situations=[
                           ('planetary', civil._APPROACHES['planetary'][:2], 1, 1, None)]),
                       s.replace('TARGET|','UNEXPECTED|'), '\n'.join(s.splitlines()[:-2])):
            with self.assertRaises(ValueError):
                read(broken)


if __name__ == '__main__':
    unittest.main()
