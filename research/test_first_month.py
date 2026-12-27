"""Regression witnesses from a fresh 4.6.2 campaign, not synthetic zeros."""
from pathlib import Path
import sys
import unittest

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lab.reconcile import replay_fixture

class InitialSettlement(unittest.TestCase):
    def test_opening_budget_is_not_a_guaranteed_delta(self):
        root=Path(__file__).with_name("regressions")/"4.6.2"
        failures={}
        for path in sorted(root.glob("*.json")):
            report=replay_fixture(path)
            self.assertEqual(report['metadata'][0]['kind'],'game')
            self.assertEqual(report['case_id'],path.stem)
            self.assertTrue(report['reproduced'])
            row=report['row']
            self.assertEqual((row['start'],row['end']),('2200.01.01','2200.02.01'))
            self.assertNotIn(row['resource'], failures)
            failures[row['resource']]=row
            # Diagnostic equality cannot be substituted for the forecast.
            self.assertAlmostEqual(row['legs'][0]['closing_net_residual'],0,places=4)
        self.assertEqual(set(failures),{'energy','minerals','food','alloys',
                                        'consumer_goods','trade','unity','influence'})
        self.assertAlmostEqual(failures['energy']['predicted'],79.98673)
        self.assertAlmostEqual(failures['energy']['actual'],83.44583)
        self.assertAlmostEqual(failures['influence']['residual'],1.0)

if __name__=='__main__':unittest.main()
