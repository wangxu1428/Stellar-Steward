"""Failures retained from a retrospective game trace, independent of victory."""
from pathlib import Path
import sys
import unittest
if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lab.reconcile import replay_fixture


class EarlyWars(unittest.TestCase):
    def test_distinct_stock_vs_income_cases(self):
        root=Path(__file__).with_name('regressions')/'4.6.2'/'native'
        found=set()
        for file in root.glob('*.json'):
            r=replay_fixture(file)
            self.assertEqual(file.stem,r['case_id'])
            self.assertTrue(r['reproduced'])
            source,=r['metadata']
            self.assertEqual((source['build'],source['kind']),('4.6.2','game'))
            row=r['row']
            leg,=row['legs']
            self.assertTrue(leg['ledger']['open']['ok'] and leg['ledger']['close']['ok'])
            self.assertFalse(row['ok'])
            gap=abs(leg['closing_net_residual'])
            # A closing net consistent with the observed inventory delta
            # is only a diagnostic. Never feed it back into this forecast.
            budget=max(.05,.001*max(abs(leg['actual']),abs(leg['actual']-leg['closing_net_residual'])))
            mark=(row['resource'],gap<=budget)
            self.assertNotIn(mark,found)
            found.add(mark)
        self.assertEqual(found,{(k,m) for k in ('alloys','minerals','food','energy','trade',
                                                 'unity','influence','consumer_goods') for m in (False,True)})


if __name__=='__main__':
    unittest.main()
