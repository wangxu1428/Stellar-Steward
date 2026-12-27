"""Synthetic protocol and generation checks. No game, profile or save reads."""
import tempfile
import unittest
from pathlib import Path

if __package__:
    from . import crisis as cr
else:
    import crisis as cr


def stream(*,smoke=False,stock=600000,contact=True,won=False,units=False):
    mode,start=('smoke',0) if smoke else ('challenge',18000)
    def line(tag,delta=0):
        return f'log: SSTCR|1|test|{mode}|{start+delta}|{tag}'
    tags='player ga scale type fresh signal scope hub1 hub2 hub3 hub4'.split()
    report=[line('CHECK|700000|2|40|25')]
    report.extend(line('PASS|'+tag) for tag in tags)
    report.extend([line('CHECK_END'),line('BEGIN|700000|2|40|25'),line('CLEAN_CREDIT'),
                   line(f'PLAYER_FLEET|{stock}|30'),line('FIRST_SHIP')])
    for d,phase,power in [(0,'SAMPLE',0),(1,'DAY1',1200000)]:
        report.extend([line(phase+'|600000|1|30|25',d),line('FLAGS_OK',d),
                       line(f'ENEMY|{power}|9|106|26|55|1|0|1',d)])
        if units and d:
            report.extend(line('UNIT|'+unit,d) for unit in [
                'MOBILE|300000|51|16|35|0|0','MOBILE|200000|15|5|10|0|0',
                'MOBILE|200000|15|5|10|0|0','FIXED|500000|1|0|0|1|0',
                'STARBASE|10000|1|0|0|0|0','OTHER|0|20|0|0|0|0',
                *['OTHER|0|1|0|0|0|0']*3])
        report.append(line('END',d))
        if not d and contact:report.append(line('CONTACT'))
    if won:
        report.extend([line('BATTLE_WON',2),line('BOMBARD|1|PLAYER',3),
                       line('THRESHOLD|1|PLAYER',5),line('FINAL_CORE',45),line('FOURTH_HUB',45),
                       line('MONTH|500000|1|22|25',90),line('FLAGS_CHANGED',90),
                       line('DEFEATED',90),line('SURVIVED',90),line('FINAL_CREDIT',90),line('END',90)])
    return '\n'.join(report)


class CrisisTests(unittest.TestCase):
    def test_isolated_generator(self):
        scratch=Path(__file__).resolve().parents[1]/'work'/'tmp'
        scratch.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='crisis-test-',dir=scratch) as tmp:
            dest=Path(tmp)
            folder=cr.build_crisis(dest,run_id='test')
            event=folder/'events/sstcr_events.txt'
            text=event.read_text('utf-8')
            self.assertIn('days_passed = 18000',text)
            self.assertIn('is_difficulty = 6',text)
            self.assertIn('setting = crisis_strength_scale value = 25',text)
            self.assertIn('id = crisis.2022',text)
            self.assertIn('id = crisis.2024',text)
            self.assertIn('id = sstcr.4 days = 1',text)
            self.assertIn('every_owned_fleet = { if = { limit = { is_mobile = yes',text)
            self.assertIn('UNIT|MOBILE|[This.GetSstcrpower]',text)
            self.assertIn('UNIT|STARBASE|[This.GetSstcrpower]',text)
            self.assertNotRegex(text,r'solar_system\s*=|\|(NEAR|REMOTE|LOCAL|DISTANT)\b')
            self.assertIn('which = machine_worlds_destroyed value = 4',text)
            self.assertIn('with_great_power_achievement',text)
            self.assertNotRegex(text,r'create_ship|create_fleet|add_modifier|multiply_crisis_strength|crisis\.200[05]|crisis\.2025')
            hooks=folder/'common/on_actions/sstcr_actions.txt'
            self.assertNotIn('on_game_start_country',hooks.read_text('utf-8'))
            self.assertIn('on_entering_battle',hooks.read_text('utf-8'))
            for path in folder.rglob('*.txt'):
                data=path.read_text('utf-8')
                self.assertEqual(data.count('{'),data.count('}'),path)
            cr.build_crisis(dest,run_id='test',automatic=True,smoke=True)
            self.assertIn('days_passed = 0',event.read_text('utf-8'))
            self.assertIn('on_game_start_country',hooks.read_text('utf-8'))
            with self.assertRaises(ValueError):cr.build_crisis(dest,run_id='injected|1')
            event.write_text('unrelated',encoding='utf-8')
            with self.assertRaises(FileExistsError):cr.build_crisis(dest)
            self.assertEqual(event.read_text('utf-8'),'unrelated')

    def test_delayed_strength_and_fleet_classes(self):
        r=cr.parse_crisis(stream(units=True),'test')
        self.assertTrue(r['challenge_ready'] and r['initial_wave_verified'])
        self.assertFalse(r['campaign_won'] or r['challenge_won'])
        s=r['samples'][1]
        self.assertEqual((s['mobile_power'],s['starbase_power']),(700000,10000))
        self.assertTrue(s['units_complete'])
        self.assertEqual(len([u for u in s['units'] if u['kind']=='MOBILE' and u['big']==5]),2)
        r=cr.parse_crisis(stream().replace('ENEMY|1200000','ENEMY|0'),'test')
        self.assertTrue(r['initial_wave_verified'])
        self.assertFalse(r['challenge_ready'] or r['day1_verified'])

    def test_identical_fleets_have_distinct_ordinals(self):
        rows=stream(units=True).splitlines()
        n=0
        for i,row in enumerate(rows):
            if '|UNIT|' in row:
                n+=1
                rows[i]=row+'|'+str(n)
        self.assertEqual(n,9)
        result=cr.parse_crisis('\n'.join(rows),'test')
        self.assertTrue(result['samples'][1]['units_complete'])
        self.assertEqual(result['samples'][1]['mobile_power'],700000)
        broken=[x for x in rows if not x.endswith('200000|15|5|10|0|0|2')]
        with self.assertRaises(ValueError):cr.parse_crisis('\n'.join(broken),'test')

    def test_stock_contact_end_are_separate(self):
        r=cr.parse_crisis(stream(won=True,stock=1000),'test')
        self.assertTrue(r['challenge_won'])
        self.assertEqual(r['mobile_power'],1000)
        self.assertFalse(r['solo_verified'])
        self.assertNotIn('stock_600k',r)
        r=cr.parse_crisis(stream(won=True,contact=False),'test')
        self.assertTrue(r['challenge_ready'] and r['crisis_ended'])
        self.assertFalse(r['challenge_won'])
        r=cr.parse_crisis(stream(won=True,smoke=True),'test')
        self.assertFalse(r['challenge_ready'] or r['challenge_won'])
        r=cr.parse_crisis(stream(won=True).split('18003|BOMBARD')[0].rsplit('\n',1)[0],'test')
        self.assertTrue(r['battles'][0]['won'])
        self.assertFalse(r['campaign_won'])

    def test_late_contact_and_no_allied_credit(self):
        text=stream(won=True,contact=False).replace('18002|BATTLE_WON',
             '18002|CONTACT\nlog: SSTCR|1|test|challenge|18002|BATTLE_WON')
        r=cr.parse_crisis(text,'test')
        self.assertTrue(r['challenge_won'])
        self.assertFalse(r['contact_on_target'])
        prefix='\nlog: SSTCR|1|test|challenge|18091|'
        for item in ('FINAL_CREDIT','CLEAN_CREDIT','SURVIVED','FOURTH_HUB'):
            bad='\n'.join(line for line in text.splitlines() if '|'+item not in line)
            self.assertFalse(cr.parse_crisis(bad,'test')['challenge_won'],item)
        self.assertFalse(cr.parse_crisis(text+prefix+'PLAYER_DESTROYED','test')['challenge_won'])
        r=cr.parse_crisis(text.replace('BOMBARD|1|PLAYER','BOMBARD|1|OTHER'),'test')
        self.assertTrue(r['others_engaged'])
        self.assertEqual(r['player_threshold_worlds'],[1])
        self.assertFalse(r['solo_verified'])
        self.assertFalse(cr.parse_crisis(text.replace('CHECK_END','NEAR'),'test')['challenge_won'])

    def test_preflight_failure(self):
        text=stream().split('|BEGIN')[0].replace('PASS|type','FAIL|type')
        self.assertTrue(cr.parse_crisis(text+'|BLOCKED','test')['blocked'])
        with self.assertRaises(ValueError):cr.parse_crisis(stream().replace('PASS|type','FAIL|type'),'test')

    def test_invalid_timing_and_wrong_fleet_cannot_win(self):
        rows=stream(won=True).splitlines()
        bad=[line for line in rows if '18045|' not in line]
        bad.extend(line.replace('18045|','18090|') for line in rows if '18045|' in line)
        with self.assertRaises(ValueError):cr.parse_crisis('\n'.join(bad),'test')
        for wrong in ('26|55|1|7|1','1|1|1|0|1','26|55|1|0|3'):
            report=cr.parse_crisis(stream(won=True).replace('1200000|9|106|26|55|1|0|1',
                                                            '1200000|9|106|'+wrong),'test')
            self.assertFalse(report['challenge_ready'] or report['challenge_won'])
        text=stream(won=True,contact=False)+'\nlog: SSTCR|1|test|challenge|18090|CONTACT'
        with self.assertRaises(ValueError):cr.parse_crisis(text,'test')

    def test_unrelated_event_must_not_supply_credit(self):
        text=stream(won=True)
        no='\n'.join(v for v in text.splitlines() if '|CONTACT' not in v)
        bad='log: SSTCR|1|test|challenge|18000|CONTACT\n'+no
        with self.assertRaises(ValueError):cr.parse_crisis(bad,'test')
        with self.assertRaises(ValueError):cr.parse_crisis(text+'\n'+text.splitlines()[-4],'test')

    def test_invalid(self):
        text=stream(units=True)
        for bad in ('',text[:-5],text.replace('|test|','|other|'),text.replace('1200000','nan'),
                    text.replace('18001|DAY1','18002|DAY1'),text.replace('|UNIT|FIXED','|UNIT|BAD'),
                    text.replace('300000|51','300000|45'),text.replace('PASS|ga','PASS|hub1')):
            with self.assertRaises(ValueError):cr.parse_crisis(bad,'test')


if __name__=='__main__':
    unittest.main()
