import unittest
from .ledger44 import schedule,settle
from .bridge44 import SCALE


SCRIPT="""namespace = ssprobe
country_event = {
 id = ssprobe.1
 immediate = { add_resource = { alloys = -10000 } }
}
country_event = {
 id = ssprobe.5
 immediate = { add_resource = { alloys = 500 trade = -50 } }
}
"""
COMMANDS="""2200.01.05 = "event ssprobe.1"
2200.01.06 = "event ssprobe.5"
"""


class Ledger(unittest.TestCase):
    def test_per_event_floor_and_order(self):
        moves=schedule(SCRIPT.replace('\n','\r\n'),COMMANDS)
        self.assertEqual(moves,[(4,'ssprobe.1','alloys',-10000*SCALE),
                               (5,'ssprobe.5','alloys',500*SCALE),(5,'ssprobe.5','trade',-50*SCALE)])
        edits=[(d,e,n) for d,e,k,n in moves if k=='alloys']
        self.assertEqual(settle(200*SCALE,edits,10*SCALE),510*SCALE)
        self.assertEqual(settle(200*SCALE,reversed(edits),10*SCALE),10*SCALE)
        self.assertEqual(settle(5,[], -6),0)

    def test_do_not_guess(self):
        for bad in (COMMANDS.replace('01.05','01.01'),COMMANDS.replace('ssprobe.1','ssprobe.2'),
                    COMMANDS.replace('01.05','01.07'),COMMANDS+'invalid'):
            with self.assertRaises(ValueError):
                schedule(SCRIPT,bad)
        for bad in (SCRIPT.replace('500','variable'),SCRIPT.replace('trade','alloys'),
                    SCRIPT.replace('ssprobe.1','ssprobe.5'),SCRIPT.replace('add_resource','if = { add_resource')):
            with self.assertRaises(ValueError):
                schedule(bad,COMMANDS)
