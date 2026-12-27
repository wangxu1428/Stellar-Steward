"""Generated observer and log protocol tests. No Steam or game process required."""
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import unittest

if __package__:
    from . import observer as obs
else:
    import observer as obs


class ObserverTests(unittest.TestCase):
    def test_out_of_range_engine_reading_does_not_silently_round(self):
        with self.assertRaises(obs.ObservationError):
            obs._number('9007199254740993')

    def setUp(self):
        base=Path(__file__).resolve().parent.parent/'work'/'tmp'
        base.mkdir(parents=True,exist_ok=True)
        temp=TemporaryDirectory(prefix='observer-',dir=base)
        self.addCleanup(temp.cleanup)
        self.dest=Path(temp.name)/'mod'
        self.folder=obs.build_observer(self.dest,run_id='A-19',on_start=True)
        self.events=(self.folder/'events/sstobs_events.txt').read_text('utf-8')

    def _sample(self,source='pulse',day=31,date='2200.02.02'):
        """Render deterministic sample tokens from emitted log statements.

        This checks generated-output/reader compatibility, not engine output.
        """
        values=dict(cal='12.50',days=str(day),size='156.75',colonies='4')
        for name in obs.RESOURCES:
            for key,amount in [('stock','1299.50'),('net','-2.75'),('revenue','3'),('expenses','5.75')]:
                values[key+'_'+name]=amount
        for name in obs.MARKET_RESOURCES:
            values['buy_'+name]='1.30'
            values['sell_'+name]='0.70'
        def replace(match):
            return values[match[1]]
        records=[]
        for row in re.findall(r'log = "([^"]+)"',self.events):
            if not row.startswith('SSTOBS|1|A-19|'+source+'|'):continue
            # Exercise both native branches. Zro is not available.
            if '|P|' in row and ('|sr_zro|' in row)!=row.endswith('|NA|NA'):continue
            row=re.sub(r'\[This\.scriptval__sstobs_(\w+)\]',replace,row.replace('[GetDate]',date))
            records.append('[12:47:10][effect]: '+row)
        self.assertEqual(len(records),4+len(obs.RESOURCES)+len(obs.MARKET_RESOURCES))
        return '\r\n'.join(records)

    def test_default_is_read_only_and_standalone(self):
        paths=[p.relative_to(self.dest).as_posix() for p in self.dest.rglob('*') if p.is_file()]
        self.assertEqual(len(paths),6)
        self.assertTrue(all(p.startswith(obs.MOD_KEY+'/') or p==obs.MOD_KEY+'.mod' for p in paths))
        all_text='\n'.join((self.dest/p).read_text('utf-8') for p in paths)
        self.assertNotRegex(all_text,r'\b(?:replace_path|add_resource|set_variable|clear_variable|set_country_flag|fire_on_action|random_list)\s*=')
        self.assertEqual(self.events.count('is_triggered_only = yes'),3)
        self.assertEqual(self.events.count('hide_window = yes'),3)
        self.assertEqual(self.events.count('trigger = { is_ai = no }'),3)
        self.assertIn('on_monthly_pulse_country = { events = { sstobs.2 } }',all_text)
        self.assertIn('on_game_start_country = { events = { sstobs.3 } }',all_text)
        self.assertIn('path="mod/'+obs.MOD_KEY+'"',all_text)
        self.assertEqual(obs.MANUAL_COMMAND,'event sstobs.1')
        for path in paths:
            text=(self.dest/path).read_text('utf-8')
            self.assertEqual(text.count('{'),text.count('}'),path)
        loc=(self.folder/'common/scripted_loc/sstobs_numbers.txt').read_text('utf-8')
        values=(self.folder/'common/script_values/sstobs_values.txt').read_text('utf-8')
        defined=set(re.findall(r'^(sstobs_\w+) = ',values,re.M))
        logged=set(re.findall(r'\[This.scriptval__(sstobs_\w+)\]',self.events))
        self.assertEqual(logged,defined)
        for name in defined:
            self.assertIn(f'name = scriptval__{name} value = value:{name} ',loc)
        self.assertEqual(values.count('trigger = market_resource_price'),22)
        self.assertEqual(values.count('trigger = resource_stockpile_compare'),14)
        self.assertEqual(values.count('trigger = resource_income_compare'),14)
        self.assertEqual(values.count('trigger = resource_expenses_compare'),14)
        self.assertEqual(values.count('trigger = resource_revenue_compare'),14)

    def test_manual_only_and_guarded_variable_fallback(self):
        folder=obs.build_observer(self.dest,automatic=False,run_id='B',use_variables=True,probe_sell=False)
        text=(folder/'events/sstobs_events.txt').read_text('utf-8')
        self.assertEqual(text.count('country_event = {'),1)
        self.assertNotIn('sstobs.2',text)
        self.assertNotIn('sstobs.3',text)
        self.assertNotIn('A-19',text)
        self.assertNotIn('scriptval__',text)
        self.assertIn('ERROR|reserved_variable',text)
        self.assertNotIn('market_sell',(folder/'common/script_values/sstobs_values.txt').read_text('utf-8'))
        for file in ('common/on_actions/sstobs_monthly.txt','common/scripted_loc/sstobs_numbers.txt'):
            self.assertNotIn('=',(folder/file).read_text('utf-8'))
        live=set()
        for m in re.finditer(r'(set_variable = \{ which = |clear_variable = |\[This\.)(sstobs_buffer_\d+)',text):
            mode,var=m.groups()
            self.assertIn('is_variable_set = '+var,text)
            if mode.startswith('set'):
                self.assertNotIn(var,live)
                live.add(var)
            elif mode.startswith('clear'):
                self.assertIn(var,live)
                live.remove(var)
            else:self.assertIn(var,live)
        self.assertEqual(live,set())
        self.assertGreater(text.count('set_variable = {'),50)

    def test_two_samples_and_price_availability(self):
        log=self._sample('start',1,'2200.01.02')+'\nOther game chatter\n'+self._sample()
        a,b=obs.parse_log(log,'A-19')
        self.assertEqual((a['source'],b['source']),('start','pulse'))
        self.assertEqual((a['days_passed'],b['days_passed']),(1,31))
        self.assertEqual(b['date'],'2200.02.02')
        self.assertEqual(b['meta'],dict(size=156.75,colonies=4))
        self.assertEqual(b['resources']['minerals'],dict(stock=1299.50,net=-2.75,revenue=3,expenses=5.75))
        self.assertEqual(b['prices']['energy'],dict(buy=1.30,sell=0.70))
        self.assertEqual(b['prices']['sr_zro'],dict(buy=None,sell=None))
        manual=self._sample('manual').replace('|1.30|0.70','|0|NA')
        frame,=obs.parse_log(manual,'A-19')
        self.assertEqual(frame['prices']['energy'],dict(buy=None,sell=None))

    def test_rejects_partial_duplicate_injected_or_mixed_samples(self):
        s=self._sample()
        rows=s.splitlines()
        examples=['unrelated',s.rsplit('\n',1)[0],s+'\n'+rows[0],'\n'.join(rows[1:]),
                  '\n'.join(rows[:4]+rows[3:]),'\n'.join(rows[:4]+rows[5:]),
                  s.replace('|1|A-19|','|2|A-19|',1),s.replace('|A-19|','|bad_id|',1),
                  s.replace('|pulse|','|manual|',1),s.replace('2200.02.02','2200.02.31'),
                  s.replace('2200.02.02','[GetDate]'),s.replace('|12.50|','|12|'),
                  s.replace('|12.50|31','|12.50|31.2'),s.replace('|4\r','|4.2\r',1),
                  s.replace('|R|food|','|R|energy|'),s.replace('|P|food|','|R|food|'),
                  s.replace('|P|food|','|X|food|'),s.replace('|END','|END|extra'),
                  s.replace('|END','|END SSTOBS|1|A-19|pulse|END'),
                  s.replace('|0.70','|NaN',1),s.replace('|1.30','|[This.bad]',1)]
        examples.extend(s.replace('1299.50',v,1) for v in ('-','NA','nan','inf','1,299','1e8','4|5','§Y9§!','9k'))
        for i,log in enumerate(examples):
            with self.subTest(i=i):
                self.assertNotEqual(s,log)
                with self.assertRaises(obs.ObservationError):obs.parse_log(log,'A-19')
        with self.assertRaises(obs.ObservationError):obs.parse_log(s,'wrong')

    def test_run_id_and_destination_guards(self):
        for value in ('','a|b','m" }','x\ny','../abc','[GetDate]','x'*65):
            with self.assertRaises(ValueError):obs.build_observer(self.dest,run_id=value)
        loc=self.folder/'common/scripted_loc/sstobs_numbers.txt'
        loc.write_text('unrelated',encoding='utf-8')
        with self.assertRaises(FileExistsError):obs.build_observer(self.dest,run_id='different')
        self.assertEqual(self.events,(self.folder/'events/sstobs_events.txt').read_text('utf-8'))


if __name__=='__main__':
    unittest.main()
