import unittest
from . import queuehook24 as q


PANEL = [{'unique': True, 'country_id': 41}, {'unique': False, 'country_id': 3},
         {'unique': True, 'country_id': 9}]
PLAN = dict(run_id='trial', panel=PANEL, start=0, stop=30)


def record(key, data):
    return ('[10:24:13][effect_impl.cpp:22746]: [2200.2.1] Log effect, file: '
            'events/sstqobs.txt line: 7. SSTQ24|trial_c' + str(key) +
            '|2200.02.01|' + data)


class TestHooks(unittest.TestCase):
    def setUp(self):
        self.pulse = 'pulse|' + '|'.join(['2', '3', '1', '1', '3', '11', '9',
                                         '1', '1', '2', '1', '1'])
        self.text = record(0, self.pulse) + '\n' + record(2, self.pulse)

    def test_sensor_definitions(self):
        files = q.files('trial', PANEL)
        self.assertEqual(len(files), 4)
        for value in files.values():
            self.assertEqual(value.count('{'), value.count('}'))
            self.assertNotIn('set_country_flag', value)
            self.assertNotIn('trial_c1', value)
        actions = files['common/on_actions/sstqobs.txt']
        self.assertIn('on_monthly_pulse_country', actions)
        self.assertIn('on_district_unqueued', actions)
        self.assertNotIn('on_ship_order', actions)
        self.assertIn('has_building_construction = yes', files['common/script_values/sstqobs.txt'])
        self.assertIn('has_country_flag = sstpanel_trial_c2', files['events/sstqobs.txt'])
        self.assertRaises(ValueError, q.files, 'trial|bad', PANEL)

    def test_no_inferred_availability_or_cancellation(self):
        text = '\n'.join([self.text, record(2, 'ship_built'), record(0, 'district_unqueued'),
                          record(0, 'district_complete')])
        result = q.parse(text, PLAN)
        a = result[41]['months']['2200.02.01']
        self.assertEqual(a['base_slots'], 11)
        self.assertEqual(a['colonies_building'], 2)
        self.assertIsNone(a['busy'])
        self.assertIsNone(a['available'])
        self.assertEqual([e['kind'] for e in result[41]['events']],
                         ['district_unqueued', 'district_complete'])
        self.assertEqual(result[9]['events'][0]['kind'], 'ship_built')

    def test_reject_incomplete_or_untrusted_records(self):
        for text in ('', self.text.splitlines()[0], self.text + '\n' + record(2, self.pulse),
                     self.text.replace('pulse|2', 'pulse|0'),
                     self.text.replace('sstqobs.txt', 'other.txt'),
                     self.text.replace('trial_c2', 'trial_c1')):
            self.assertRaises(ValueError, q.parse, text, PLAN)
