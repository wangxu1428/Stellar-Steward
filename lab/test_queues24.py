import json
import unittest
from .queues24 import read, diff


def save(queues, items):
    def table(name, entries):
        body = ''.join(f'\t\t\t{k}=\n\t\t\t{{\n{v}\t\t\t}}\n' for k, v in entries)
        return f'\t\t{name}=\n\t\t{{\n{body}\t\t}}\n'

    return ('version="Corona Borealis v4.6.2"\nconstruction=\n{\n'
            '\tqueue_mgr=\n\t{\n' + table('queues', queues) + '\t}\n'
            '\titem_mgr=\n\t{\n' + table('items', items) + '\t}\n}\n')


def queue(key, ids=(), owner=7, kind='ships', slots=1, disabled=False):
    body = ('\t\t\t\titems=\n\t\t\t\t{\n\t\t\t\t\t' + ' '.join(map(str, ids)) +
            ' \n\t\t\t\t}\n') if ids else ''
    body += f'\t\t\t\towner={owner}\n'
    if slots is not None:
        body += f'\t\t\t\tsimultaneous={slots}\n'
    body += f'\t\t\t\ttype={kind}\n'
    if disabled:
        body += '\t\t\t\tdisabled=yes\n'
    return key, body


def item(key, queue_id, progress, kind='ship', name=''):
    body = f'\t\t\t\tqueue={queue_id}\n\t\t\t\tpaying_country=7\n'
    if progress is not None:
        body += f'\t\t\t\tprogress={progress}\n'
    body += f'\t\t\t\tprogress_needed=60\n\t\t\t\tbuildable_{kind}=\n\t\t\t\t{{\n'
    if name:
        body += f'\t\t\t\t\tbuilding="{name}"\n'
    return key, body + '\t\t\t\t}\n'


class TestQueues(unittest.TestCase):
    def test_lanes_and_positions(self):
        text = save([queue(1, [10, 11, 12], slots=2), queue(2, slots=3),
                     queue(3, [13], slots=5, disabled=True), queue(4, owner=8, kind='planet')],
                    [item(10, 1, 20, 'colony_ship'), item(11, 1, 39.6), item(12, 1, 0),
                     item(13, 3, 5)])
        states = read(text, [7, 8, 9])
        self.assertEqual(read(text.replace('\n', '\r\n'), [7, 8, 9]), states)
        json.dumps(states, allow_nan=False)
        a = states[7]
        self.assertEqual((a['slots'], a['busy'], a['available'], a['disabled']), (10, 2, 3, 5))
        self.assertEqual([p['state'] for p in a['projects']], ['active', 'active', 'queued', 'disabled'])
        self.assertEqual(states[8]['slots'], 0)
        self.assertIsNone(states[9]['slots'])
        self.assertIsNone(diff(states[7], states[9])['disappeared'])

    def test_uncertain_occupancy(self):
        for progress in (None, 0, 60):
            row = read(save([queue(1, [10])], [item(10, 1, progress)]), [7])[7]
            self.assertEqual(row['slots'], 1)
            self.assertIsNone(row['busy'])
            self.assertIsNone(row['available'])
            self.assertIsNone(row['projects'][0]['state'])
        row = read(save([queue(1, slots=None)], []), [7])[7]
        self.assertIsNone(row['slots'])
        self.assertIsNone(row['available'])

    def test_project_identity_and_deltas(self):
        def projects(key, progress, name):
            return read(save([queue(3, [key], kind='planet')],
                             [item(key, 3, progress, 'planet_building', name)]), [7])[7]

        a = projects(6, 14.3, 'foundry')
        b = projects(6, 17.9, 'foundry')
        self.assertEqual(diff(a, b)['changed'][0]['progress_delta'], 3.6)
        for replacement in (projects(6, 1, 'mine'), projects(16777222, 1, 'foundry')):
            result = diff(a, replacement)
            self.assertEqual(result['disappeared'], a['projects'])
            self.assertEqual(result['appeared'], replacement['projects'])
            self.assertFalse(result['changed'])
            self.assertNotIn('completed', result)
            self.assertNotIn('cancelled', result)

    def test_reject_dangling_or_duplicate_references(self):
        for text in (save([queue(1, [10])], []),
                     save([queue(1, [10])], [item(10, 2, 3)]),
                     save([queue(1, [10, 10])], [item(10, 1, 3)]),
                     save([queue(1), queue(1)], []),
                     save([queue(1)], []).replace('4.6.2', '4.6.3')):
            with self.assertRaises(ValueError):
                read(text, [7])
