"""Synthetic daily captures. This test never starts Stellaris."""
import re
import unittest
from lab import orders16 as probe


def sample(day,stock=500,constructor=1):
    def row(label):
        return f'SSTORD|2|trial|2200.01.{day+1:02d}|'+label
    n = len(probe.RESOURCES)
    records = [row('BEGIN|'+str(day)),row('stock|'+str(stock)+'|500'*(n-1)),row('net'+'|5'*n)]
    counts = [str((constructor if k=='constructor' else 0)+1) for k in probe.COUNTS]
    records.extend(row('C'+str(i)+'|'+'|'.join(counts[i:i+8])) for i in range(0,len(counts),8))
    return '\n'.join(records+[row('END')])


def signal(day,action,detail):
    return f'SSTORD|2|trial|2200.01.{day+1:02d}|ACTION|{action}|{detail}'


class OrderProbeTests(unittest.TestCase):
    def test_every_on_action_checks_the_owner_of_the_firing_scope(self):
        files=probe.order_files('trial')
        sections=files['events/sstlab_orders.txt'].split('\n\n')[1:]
        hooks=files['common/on_actions/sstlab_orders.txt'].splitlines()
        self.assertEqual(len(sections),len(hooks)+1)
        gate='is_multiplayer = no is_ironman = no has_country_flag = sstlab_observed'
        self.assertIn('trigger = { '+gate+' }',sections[0])
        for section,hook in zip(sections[1:],hooks,strict=True):
            match=re.fullmatch(r'on_(\w+) = \{ events = \{ (sstord\.\d+) \} \}',hook)
            self.assertIsNotNone(match)
            name,token=match.groups()
            with self.subTest(action=name):
                self.assertIn('\n    id = '+token+'\n',section)
                self.assertIn('|ACTION|'+name+'|',section)
                self.assertEqual(section.count('trigger = '),1)
                self.assertIn('trigger = { exists = owner owner = { '+gate+' } }',section)
                self.assertLess(section.index('trigger = '),section.index('immediate = '))

    def test_unsupported_ship_is_opaque_and_another_run_is_rejected(self):
        event = signal(0,'ship_built','other')
        f = sample(0)
        row = probe.parse_orders(f+'\n'+event,'trial')[0]
        self.assertEqual(row['signals'],[dict(action='ship_built',detail='other')])
        self.assertFalse(probe.changes([row])[0]['stock_delta'])
        with self.assertRaises(ValueError):
            probe.parse_orders(f+'\n'+event.replace('trial','foreign'),'trial')

    def test_reject_misattributed_or_out_of_time_actions(self):
        def decorate(log):
            head=('[09:23:46][effect_impl.cpp:22746]: [2200.1.1] Log effect, file: '
                  'events/sstlab_orders.txt line: 27. ')
            return '\n'.join(head+x for x in log.splitlines())
        action=signal(0,'ship_built','constructor')
        raw=sample(0)+'\n'+action
        trace=decorate(raw)
        self.assertEqual(probe.parse_orders(trace,'trial'),probe.parse_orders(raw,'trial'))
        for bad in (trace.replace('events/sstlab_orders.txt','events/unrelated.txt'),
                    trace.replace('[2200.1.1]','[2200.1.2]'),
                    decorate(sample(0))+'\n'+action,
                    sample(0)+'\n'+sample(1)+'\n'+action):
            with self.assertRaises(ValueError):
                probe.parse_orders(bad,'trial')

    def test_real_action_names_and_read_only_generation(self):
        files = probe.order_files('trial')
        events = files['events/sstlab_orders.txt']
        hooks = files['common/on_actions/sstlab_orders.txt']
        for action in ('on_ship_order','on_ship_built','on_building_mining_station',
                       'on_building_research_station','on_leader_hired','on_building_queued',
                       'on_district_queued','on_building_unqueued','on_district_unqueued'):
            self.assertIn(action+' = {',hooks)
        self.assertEqual(events.count('has_country_flag = sstlab_observed'),len(hooks.splitlines())+1)
        for content in files.values():
            self.assertNotIn('build_space_station_order',content)
            self.assertEqual(content.count('{'),content.count('}'))
            self.assertNotRegex(content,r'add_resource|set_variable|set_country_flag|create_ship|remove_')
        with self.assertRaises(ValueError):
            probe.order_files('unsafe"')

    def test_coincident_actions_are_never_fused_with_spending(self):
        action = signal(1,'ship_order','constructing_mining_station')
        text = '\n'.join([sample(0),action,sample(1,425),action,sample(2,425,2),
                          signal(2,'ship_built','constructor')])
        frames = probe.parse_orders(text,'trial',start=0,stop=2)
        changes = probe.changes(frames)
        self.assertEqual(len(changes),2)
        self.assertEqual(changes[0]['stock_delta'],{'minerals':-75})
        self.assertEqual(len(changes[0]['signals']),2)
        self.assertEqual(changes[1]['stock_delta'],{})
        self.assertEqual(changes[1]['count_delta'],{'constructor':1})
        self.assertEqual(changes[1]['signals'],[{'action':'ship_built','detail':'constructor'}])

    def test_missing_or_invalid_data_fail_closed(self):
        f = sample(0)
        for invalid in ('',f+'\n'+sample(2),f+'\n'+f,f.replace('trial','other',1),
                        f.replace('|C0|1','|C0|0'),f.replace('|C0|1','|C0|1.1'),
                        f.replace('stock|500','stock|[unresolved]'),f.replace('|BEGIN|0','|BEGIN|2'),
                        f.replace('|C8|','|C7|'),f.rsplit('\n',1)[0],
                        f+'\n'+signal(1,'leader_hired','scientist'),
                        f+'\n'+signal(0,'ship_built','made_up'),
                        f+'\n'+signal(0,'wrong','other')):
            with self.subTest(invalid=invalid[-100:]),self.assertRaises(ValueError):
                probe.parse_orders(invalid,'trial')
        for bounds in (dict(start=1),dict(stop=1)):
            with self.assertRaises(ValueError):
                probe.parse_orders(f,'trial',**bounds)
