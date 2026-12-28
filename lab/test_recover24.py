import unittest
from . import observer, recover24


class DroppedRowTests(unittest.TestCase):
    def setUp(self):
        fields = ['BEGIN|2200.02.01','CAL|12.5|30','META|102|2']
        fields += ['R|'+name+'|132|2|3|1' for name in observer.RESOURCES if name!='trade']
        fields += ['P|'+name+'|1.3|0.7' for name in observer.MARKET_RESOURCES]+['END']
        self.lines = ['SSTROW|1|case24|pulse|'+s for s in fields]
        self.ledger = {k:{r:v for r in observer.RESOURCES} for k,v in
                       [('net',2),('stock',132),('income',3),('expenses',1)]}
        self.ledger['budget_residuals'] = {}

    def test_only_for_offline_analysis(self):
        data = recover24.compare(self.lines,'case24','2200.02.01',self.ledger)
        self.assertFalse(data['eligible_for_live_trial'])
        self.assertEqual(data['from_save']['net'],2)
        self.assertEqual(data['missing'],'trade')

    def test_mismatch(self):
        with self.assertRaises(ValueError):
            recover24.compare(self.lines,'case24','2200.03.01',self.ledger)
        with self.assertRaises(ValueError):
            recover24.compare(self.lines[:5]+self.lines[6:],'case24','2200.02.01',self.ledger)
        self.ledger['net']['alloys'] = 4
        with self.assertRaises(ValueError):
            recover24.compare(self.lines,'case24','2200.02.01',self.ledger)
