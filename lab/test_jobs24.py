import json
import unittest

from lab import jobs24


def _block(name, text, n):
    t = '\t' * n
    return f'{t}{name}=\n{t}{{\n{text}{t}}}\n'


def _sample(worlds):
    """Each world is (colony, country, civilians, open mining slots, hive)."""
    owners, planets, colonies, groups, jobs = {}, '', '', '', ''
    for i, owner, spare, slots, hive in worlds:
        owners.setdefault(owner, []).append(i)
        planets += _block(i+500, f'\t\t\tcolony={i}\n\t\t\towner={owner}\n', 2)
        groups += _block(i, f'\t\tplanet={i}\n\t\tsize={spare+50}\n', 1)
        colonies += _block(i, f'\t\tnum_pops={spare+50}\n' +
                           _block('pop_groups', f'\t\t\t{i}\n', 2) +
                           _block('pop_jobs', f'\t\t\t{i*2} {i*2+1}\n', 2), 1)
        kinds = ('maintenance_drone', 'mining_drone') if hive else ('civilian', 'miner')
        for j, name in enumerate(kinds):
            amount, cap = (50, slots+50) if j else (spare, -1)
            entries = f'\t\t\t{{\n\t\t\t\tpop_group={i}\n\t\t\t\tamount={amount}\n\t\t\t}}\n'
            jobs += _block(i*2+j, f'\t\ttype="{name}"\n\t\tplanet={i}\n'
                           f'\t\tworkforce_limit={cap}\n\t\tmax_workforce={cap}\n'
                           f'\t\tworkforce={amount}\n\t\tautomated_workforce=0\n'
                           '\t\tautomated_workforce_limit=0\n' +
                           _block('pop_groups', entries, 2), 1)
    countries = ''.join(_block(k, f'\t\tcapital={ids[0]}\n' +
                               _block('owned_planets', '\t\t\t'+' '.join(map(str,ids))+'\n', 2), 1)
                        for k, ids in owners.items())
    return (_block('country', countries, 0) + _block('planets', _block('planet', planets, 1), 0) +
            _block('colony', colonies, 0) + _block('pop_groups', groups, 0) +
            _block('pop_jobs', jobs, 0))


class Jobs(unittest.TestCase):
    def test_world_boundaries_and_hive(self):
        raw = _sample([(4, 10, 160, 60, False), (9, 10, 70, 180, False),
                       (2, 11, 200, 200, True)])
        panel = jobs24.read(raw.replace('\n', '\r\n'), [10, 11, 12])
        json.dumps(panel, allow_nan=False)
        self.assertEqual(panel[10]['jobs'], [1, 1, 0])
        self.assertEqual(panel[10]['local_pairs'], [0, 0])
        planet = panel[10]['planets'][1]
        self.assertFalse(planet['is_capital'])
        self.assertEqual(planet['by_kind']['miner'], {'assigned':50, 'vacancy_upper':180})
        self.assertEqual(panel[11]['jobs'], [None, 2, 0])
        self.assertEqual(panel[12]['jobs'], [None]*3)
        self.assertIsNone(panel[12]['planets'])

    def test_unknown_vs_empty(self):
        raw = _sample([(4, 10, 100, 0, False)])
        actual = jobs24.read(raw, [10])[10]
        self.assertEqual(actual['jobs'], [1, 0, 0])
        for modified in (raw.replace('workforce=50\n', 'workforce=-1\n'),
                         raw.replace('\t\tworkforce=50\n', '')):
            unknown = jobs24.read(modified, [10])[10]
            self.assertEqual(unknown['jobs'], [1, None, 0])
            self.assertEqual(jobs24.diff(actual, unknown)['jobs'], [0, None, 0])
        missing = jobs24.read(raw.replace('\t9=\n', '\t99=\n'), [10])[10]
        self.assertEqual(missing['jobs'], [None]*3)
        with self.assertRaisesRegex(ValueError, 'overassignment'):
            jobs24.read(raw.replace('amount=50', 'amount=60'), [10])

    def test_transfer_changes_and_unknown_country(self):
        before = jobs24.read(_sample([(4, 10, 100, 0, False), (5, 10, 10, 200, False)]), [10,11])
        after = jobs24.read(_sample([(4, 10, 300, 100, False), (5, 11, 10, 200, False)]), [10,11])
        change = jobs24.diff(before[10], after[10])
        self.assertEqual(change['jobs'], [2,-1,0])
        self.assertEqual(change['removed'][0]['colony_id'], 5)
        self.assertEqual(change['changed'][0]['civilian'], 200)
        self.assertEqual(change['changed'][0]['by_kind']['miner']['after']['vacancy_upper'], 100)
        self.assertIsNone(jobs24.diff(before[11], after[11])['added'])
        self.assertEqual(jobs24.diff(after[10], before[10])['added'][0]['colony_id'], 5)
        with self.assertRaisesRegex(ValueError, 'different countries'):
            jobs24.diff(before[10], after[11])
        with self.assertRaisesRegex(ValueError, 'owner'):
            jobs24.read(_sample([(4, 10, 100, 0, False)]).replace('owner=10', 'owner=11'), [10])
