"""Synthetic engine-format trajectories. No user profile or live game dependency."""
import json
import unittest

from lab import observer
from lab.program import date
from lab.test_civil import frame as civil_frame
from lab.test_crisis import stream
from lab.test_fleet import sample
from lab.test_parity import record
from lab.test_program import log
from lab.test_progress import frame
from research.trajectory14 import analyze_log


def fixture(months=36, *, loss_day=None, missing=False, arm=None):
    """Monthly stock grows by 10 even when its reported net is negative."""
    rows = ['Game Version: Corona Borealis v4.6.2', 'ignored PRIVATE_CHATTEXT',
            'SSTLAB|1|test|READY|2200.01.01']
    for m in range(months + 1):
        d = date(30*m)
        src = 'pulse' if m else 'manual'
        count = 1 if m < 3 or m >= 29 else 2
        data = [f'BEGIN|{d}', f'CAL|12.5|{30*m}', f'META|{50+m}|{count}']
        for k in observer.RESOURCES:
            net = (-5 if m < 18 else 500 if m == 18 else 7) if k == 'alloys' else 2
            data.append(f'R|{k}|{100+10*m}|{net}|{net+5}|5')
        data += [f'P|{k}|NA|NA' for k in observer.MARKET_RESOURCES]
        rows.extend(f'SSTOBS|1|test|{src}|{r}' for r in data + ['END'])
        if m == 18:
            rows.append('SST_ATTRITION|test|COLONIZED|' + d)
        if m == 28:
            rows.append('SST_ATTRITION|test|WAR_ENTERED|' + d)
        if m == 29:
            rows.extend('SST_ATTRITION|test|' + k + '|' + d for k in ('TRANSFER_OUT', 'CONQUERED_FROM_US'))
        if m % 12 == 0 or (m == months and loss_day is None):
            kind = 'OPEN' if not m else 'END' if m == months and loss_day is None else 'MEASURE'
            power = m * 5 + 100 if m <= 24 else 90
            naval = '0|0' if not m else f'{m+10}|30'
            research = f'{m}|10|20'
            if missing and m == 24:
                research = '?|10|20'
                naval = '?|30'
            fleet = sample(d, (str(power),), 'test').replace('NAVAL|15|50', 'NAVAL|' + naval)
            rows.append(fleet.replace('RESEARCH|23.875|0|-1.25', 'RESEARCH|' + research))
            rows.append(record('test', date=d))
            flags = ('at_war',) if m >= 30 else ()
            if arm == 'sprint':
                flags += ('policy_active',)
            rows.extend(frame(d, 'test', values={'days_passed': 30*m}, observed={'flags': flags}))
            if arm:
                rows.append(f'SST_ARM|test|{arm}|{d}')
            rows.append(f'SSTLAB|1|test|{kind}|{d}')
        if m == 0:
            rows.extend([record('test', date=date(1)), 'SSTLAB|1|test|CONTROL|' + date(1)])
    if loss_day is not None:
        rows.append('SST_ATTRITION|test|END_LOSS|' + date(loss_day))
    return '\n'.join(rows) + '\n'


class Trajectories(unittest.TestCase):
    def test_sprint_pairs_and_required_civil_coverage(self):
        plan = dict(run_id='test', start=0, stop=60, template='steady', civil=1,
                    checkpoint_dates=[date(0), date(60)], policy={'sprint': {'verified':'static_round_trip'}})
        first = civil_frame(date(30), 'test', actual=('consumer_goods',),
                            risks=[dict(estimate=2, flags=('unrest_timer','controller_is_owner'))])
        second = civil_frame(date(60), 'test', deficit=('consumer_goods',),
                             states=('planetary_revolt',), situations=[('planetary', (), 25, 3, {})])
        for arm in ('sprint', 'sprint_reference'):
            plan['params'] = {'controller':arm}
            base = fixture(2, arm=arm)
            text = base + first + '\n' + second
            result = analyze_log(text, plan=plan)
            self.assertEqual(result['evidence']['sprint_arm'], arm)
            self.assertFalse(result['evidence']['controller_verified'])
            self.assertEqual(result['evidence']['policy_flag'], arm == 'sprint')
            current = result['civil']
            self.assertEqual(current['months'], 2)
            self.assertEqual(current['actual_deficit_months']['consumer_goods'], 1)
            self.assertEqual(current['deficit_situation_months']['consumer_goods'], 1)
            self.assertEqual(current['first_positive_pressure'], date(30))
            self.assertEqual(current['first_timer'], date(30))
            self.assertEqual(current['first_revolt'], date(60))
            for bad in (base, base + first, base + second, text.replace('SST_ARM|', '', 1),
                        text.replace('SST_ARM|test|', 'SST_ARM|other|'),
                        text.replace('SST_CIVIL|test|', 'SST_CIVIL|other|')):
                with self.assertRaises(ValueError):
                    analyze_log(bad, plan=plan)
            with self.assertRaises(ValueError):
                analyze_log(text, plan=plan | {'policy':{}})
        self.assertIsNone(analyze_log(fixture())['civil'])

    def test_actual_lab_protocol_short(self):
        out = analyze_log(log('sensitive_tag'))
        self.assertEqual(out['coverage']['sample'], 'short')
        self.assertIsNone(out['checkpoints'][-1]['rolling'])
        self.assertFalse(out['coverage']['observed_2250_checkpoint'])
        self.assertFalse(out['evidence']['mobile_contact_observed'])
        self.assertFalse(out['evidence']['controller_verified'])
        self.assertNotIn('sensitive_tag', json.dumps(out, allow_nan=False))

    def test_symmetric_window_ignores_same_day_and_does_not_fill(self):
        out = analyze_log(fixture())
        self.assertNotIn('PRIVATE_CHATTEXT', json.dumps(out, allow_nan=False))
        self.assertEqual(out['coverage']['sample'], 'longitudinal')
        early, complete, lost = out['colony_windows']
        self.assertFalse(early['full_window'])
        self.assertFalse(lost['full_window'])
        self.assertIsNone(early['change_in_mean']['alloys_net'])
        self.assertEqual((early['source'], early['count'], lost['count']), ('owned_planets_delta', 1, -1))
        self.assertEqual(complete['source'], 'colonized')
        self.assertEqual(complete['fleet_support'], 'single_pair')
        self.assertEqual(complete['before']['checkpoints'], ['2201.01.01'])
        self.assertEqual(complete['after']['checkpoints'], ['2202.01.01'])
        self.assertEqual(complete['before']['mean']['alloys_net'], -5)
        self.assertEqual(complete['after']['mean']['alloys_net'], 7)
        delta = complete['change_in_mean']
        self.assertEqual(delta['alloys_stock'], 130)
        self.assertEqual(delta['alloys_net'], 12)
        self.assertEqual(delta['research_net'], 12)
        self.assertEqual(delta['mobile_power'], 60)
        self.assertEqual(delta['naval_used'], 12)
        self.assertGreater(complete['nearby_anchors'], 0)

    def test_gap_and_fleet_growth_are_not_stock_deltas_or_casualties(self):
        out = analyze_log(fixture(), targets={'alloys': 4, 'exotic_gases': 5})
        self.assertEqual(out['pulse_gaps']['alloys']['below'], 17)
        self.assertEqual(out['pulse_gaps']['alloys']['peak_gap'], 9)
        self.assertEqual(out['pulse_gaps']['exotic_gases']['mean_gap'], 3)
        a, b, c, d = out['checkpoints']
        self.assertIsNone(a['naval_ratio'])
        self.assertIsNone(b['change']['naval_ratio'])
        self.assertEqual(b['rolling']['alloys']['mean_gap'], 9)
        self.assertEqual(b['change']['stock']['alloys'], 120)
        self.assertEqual(c['change']['per_month']['naval_used'], 1)
        self.assertEqual(c['change']['per_month']['mobile_power'], 5)
        self.assertGreater(c['naval_ratio'], 1)
        self.assertEqual(d['change']['mobile_power'], -130)
        self.assertEqual(d['change']['owned_planets'], -1)
        self.assertTrue(out['observed_declines'][-1]['war_signal'])
        self.assertEqual(out['evidence']['country_battles'], 0)
        self.assertIsNone(out['evidence']['ship_casualties'])
        self.assertIsNone(out['evidence']['replacement_cost'])

    def test_unknowns_not_zero(self):
        out = analyze_log(fixture(missing=True))
        row = out['checkpoints'][2]
        self.assertIsNone(row['research_net'])
        self.assertIsNone(row['naval_ratio'])
        self.assertIsNone(row['change']['per_month']['naval_used'])
        w = out['colony_windows'][1]
        self.assertIsNone(w['change_in_mean']['research_net'])
        self.assertEqual(w['change_in_mean']['society'], 0)
        small = analyze_log(fixture(), window=2)['colony_windows'][1]
        self.assertEqual(small['fleet_support'], 'none')
        self.assertIsNone(small['change_in_mean']['mobile_power'])

    def test_terminal_loss_is_not_an_end_checkpoint(self):
        out = analyze_log(fixture(28, loss_day=853))
        self.assertEqual(out['coverage']['last_checkpoint'], date(720))
        self.assertEqual(out['coverage']['last_month'], date(840))
        self.assertEqual(out['evidence']['country_loss_date'], date(853))
        with self.assertRaises(ValueError):
            analyze_log(fixture(28, loss_day=910))

    def test_war_callbacks_are_not_additive_casualties(self):
        text = fixture().replace('SST_ATTRITION|test|WAR_ENTERED',
            'SST_ATTRITION|test|STATE_PLANETARY_REVOLT|2202.03.01\n'
            'SST_ATTRITION|test|STATE_PLANETARY_REVOLT|2202.04.01\n'
            'SST_ATTRITION|test|WAR_ENTERED')
        out = analyze_log(text)
        ev = out['evidence']
        self.assertEqual(ev['event_days'][-1], dict(date=date(870),
            observed={'TRANSFER_OUT': 1, 'CONQUERED_FROM_US': 1}))
        self.assertEqual(ev['state_pulses']['STATE_PLANETARY_REVOLT'],
                         dict(first=date(780), last=date(810), readings=2))
        self.assertFalse(ev['combat_observed'])
        self.assertIsNone(ev['ship_casualties'])
        self.assertEqual(out['pulse_gaps']['alloys']['longest_below_months'], 17)
        self.assertEqual(out['pulse_gaps']['alloys']['first_below'], date(30))

    def test_contact_and_lost_battle_distinct(self):
        lines = stream(smoke=True) + '\nSSTCR|1|test|smoke|12|BATTLE_LOST\n'
        out = analyze_log(fixture() + lines)
        ev = out['evidence']
        self.assertTrue(ev['mobile_contact_observed'])
        self.assertEqual(ev['first_contact'], '2200.01.01')
        self.assertEqual(ev['country_battles_lost'], 1)
        self.assertEqual(out['checkpoints'][1]['change']['country_battles_lost'], 1)
        self.assertIsNone(ev['ship_casualties'])
        with self.assertRaises(ValueError):
            analyze_log(fixture() + lines + 'SSTCR|1|test|smoke|20|MONTH|50000|1|3|25\n')

    def test_strict_coverage_and_run_identity(self):
        text = fixture()
        for broken in (
            text[:text.rindex('SSTLAB|')],
            text.replace('SSTLAB|1|test|MEASURE|2201.01.01', ''),
            text.replace('CAL|12.5|30\n', 'CAL|12.5|0\n'),
            text.replace('SSTOBS|1|test|pulse|END', '', 1),
            text + 'SST_FLEET|test|BEGIN|2204.01.01|2\n',
            text + 'SST_FLEET|te',
            text + 'SST_PROGRESS|test|ACTION|2203.04.03|building_complete|other\n',
            '\n'.join(l for l in text.splitlines() if 'SST_PARITY|test|FLAG|is_ai' not in l),
            text + 'SST_ATTRITION|other|WAR_BEGIN|2200.01.02\n',
            text.replace('SST_PROGRESS|test|BEGIN', 'SST_PROGRESS|xx|BEGIN', 1),
            text.replace('SST_PARITY|test|END|2200.01.02', ''),
            text.replace('SST_ATTRITION|test|COLONIZED|2201.07.01',
                         'SST_ATTRITION|test|COLONIZED|2205.01.01'),
            text.replace('4.6.2', '4.5.1'),
            text.replace('SSTLAB|1|test|END', 'SSTLAB|1|test|MEASURE'),
            text + text,
        ):
            with self.subTest(length=len(broken)), self.assertRaises(ValueError):
                analyze_log(broken)

    def test_manifest_and_validation(self):
        text = fixture()
        plan = dict(run_id='test', start=0, stop=1080, template='steady',
                    checkpoint_dates=list(map(date, range(0, 1081, 360))), params={'controller':'passive'})
        self.assertTrue(analyze_log(text, plan=plan)['schedule_checked_against_plan'])
        for kwargs in ({'window': True}, {'window': 0}, {'targets': {'private': 4}},
                       {'targets': {'trade': float('nan')}}, {'targets': {'trade': True}},
                       {'plan': plan | {'stop': 1440}}, {'plan': plan | {'run_id': 'unknown'}}):
            with self.assertRaises(ValueError):
                analyze_log(text, **kwargs)
        with self.assertRaises(ValueError) as error:
            analyze_log(text.replace('META|50|1', 'META|SECRET_FIELD|1'))
        self.assertNotIn('SECRET_FIELD', str(error.exception))


if __name__ == '__main__':
    unittest.main()
