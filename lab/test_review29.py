"""The modifier can still be present at zero progress on the sampled day."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from . import program as p
from .review29 import inspect


class ShortfallTrace(unittest.TestCase):
    def test_require_modifier_and_removal_receipts(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)/'def29test'
            (folder/'logs').mkdir(parents=True)
            (folder/'probe29.json').write_text(json.dumps({'branch':'net'}))
            rows=[]
            prefix='SSTOBS|1|def29test|pulse|'
            for i in range(1,21):
                rows.extend([prefix+'BEGIN|'+p.date(i*30),prefix+'R|alloys|10|5|8|3',prefix+'END'])
                if 2<=i<20:
                    stamp='SS29|'+p.date(i*30+5)+'|'
                    if i<=5:
                        rows.extend([stamp+'invest',stamp+'first',stamp+'stock|10|0.5|0.5',
                                     stamp+'progress|'+str(25-5*i)])
                    else:
                        rows.append(stamp+'stock|10|0|0')
            trace=folder/'logs/game.log'
            trace.write_text('\n'.join(rows))
            self.assertEqual(inspect(folder,'net')[2],[15,10,5,0])
            for line in ['invest','progress|0','stock|10|0|0']:
                trace.write_text('\n'.join(row for row in rows if not row.endswith('|'+line)))
                with self.assertRaises((KeyError,ValueError)):
                    inspect(folder,'net')
