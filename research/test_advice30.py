import unittest
from .advice30 import evaluate
from .economy30 import Quote
from .rules30 import typical
from .finance30 import structure,WIDTH


class Planner(unittest.TestCase):
    def test_exit(self):
        table={'food':{'stages':[(25,{'growth':-.1}),(50,{'growth':-.3})],
                       'options':{'cut':{'extra':.5}}}}
        quote=vars(Quote(1.3,.7,True,True))
        def step(amount):
            return dict(ledger={'food':[4,5]},orders={'food':amount},
                        flow={'food':-1},quotes={'food':quote},replacement={'food':1.3})
        plan=dict(name='meter',exposure={'growth':3,'extra':2},stock={'food':2},wallet=10,
                  active={'food':dict(option='cut',progress=23,remaining_cost=1)},
                  months=[step(-1),step(3)])
        r=evaluate(table,{},plan,{'food':1},None)
        self.assertAlmostEqual(r['components']['cash'],-3.2)
        self.assertEqual(r['progress']['food'],[25,24])
        self.assertAlmostEqual(r['components']['modifiers'],.8)
        plan['exposure'].pop('extra')
        self.assertEqual(evaluate(table,{},plan,{'food':1},None)['missing'],['extra'])

    def test_stock_and_wallet(self):
        plan=dict(name='test',exposure={},stock={},wallet=10,months=[dict(wallet_flow=-11)])
        with self.assertRaises(ValueError):
            evaluate({}, {},plan,{},None)

    def test_covered_actions(self):
        *_,lost,legal,nxt=structure()
        safe=legal[:WIDTH]&~lost[:WIDTH]&(nxt[:WIDTH]//WIDTH==0)
        self.assertTrue(safe.any(axis=1).all())
        self.assertFalse(safe[:,4].any())
