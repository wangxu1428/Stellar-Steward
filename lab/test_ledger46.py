import unittest
from . import ledger46
from .test_program import log


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.plan = dict(run_id='test', panel=[dict(unique=True, player=True)])
        obs = [s for s in log('test').splitlines() if 'SSTOBS|1|test|pulse|' in s]
        main = [s.replace('SSTOBS|1|test|', 'SSTROW|1|test_c0|') for s in obs]
        self.text = '\n'.join(obs + main + [s.replace('SSTROW', 'SSTALT') for s in main])

    def read(self, text):
        return ledger46.read(text, self.plan, '2200.02.01', '2200.03.01')

    def test_monthly_state(self):
        rows = self.read(self.text)
        self.assertEqual([x['date'] for x in rows['test_c0']], ['2200.02.01', '2200.03.01'])

    def test_lost_duplicate_or_changed_mirror(self):
        for text in [self.text.replace('SSTALT', 'lost', 1), self.text + '\n' + self.text,
                     self.text.replace('SSTALT|1|test_c0|pulse|META|50', 'SSTALT|1|test_c0|pulse|META|51', 1)]:
            self.assertRaises(ValueError, self.read, text)

    def test_independent_player_and_calendar_checks(self):
        self.assertRaises(ValueError, self.read, self.text.replace('META|50', 'META|49', 1))
        self.assertRaises(ValueError, ledger46.read, self.text, self.plan, '2200.02.01', '2200.04.01')
        self.assertRaises(ValueError, self.read, self.text.replace('test_c0', 'test_c1'))

    def test_schedule(self):
        saves = {'autosave_2200.04.01.sav': [0, 'a'*64]}
        ledger46.checkpoints(saves, 3, '2200.02.01', '2200.05.01')
        self.assertRaises(ValueError, ledger46.checkpoints, saves, 2, '2200.02.01', '2200.05.01')
        self.assertRaises(ValueError, ledger46.checkpoints, {}, 3, '2200.02.01', '2200.05.01')
