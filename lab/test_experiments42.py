import unittest
from .experiments42 import Study, parse, make, fingerprints,background
from .check42 import check_scope,delta
from research.replay42 import scope_predictions
from research.scopes42 import Frame,Snapshot


class Lab(unittest.TestCase):
    def test_controlled_profiles(self):
        for name in ('clock','phase'):
            a,b=make(name),make(name+'_control')
            self.assertEqual(a.schedule,b.schedule)
            self.assertEqual(a.months,b.months)
            x,y=map(lambda p:fingerprints(p.material()),(a,b))
            self.assertEqual(x.keys(),y.keys())
            self.assertEqual([k for k in x if x[k]!=y[k]],['events/ssprobe.txt'])
        p=Study(2)
        p.at(3,'')
        for d in (1,3,60):
            with self.assertRaises(ValueError):
                p.at(d,'')
        with self.assertRaises(ValueError):
            make('missing')

    def test_truncated_malformed_or_reordered(self):
        cmd='[2200.1.3] Log effect, SSX42|2200.01.03|command|5'
        obs='[2200.1.3] Log effect, SSX42|2200.01.03|seen|1'
        end='SSX42|2200.01.03|done|5'
        def run(*lines):
            return parse('\n'.join(lines),{2:5})
        self.assertEqual(run(cmd,obs,end),[(2,'seen','1')])
        for order in [(cmd,obs),(end,cmd),(cmd,cmd,end),(cmd,obs[:-1],end),
                      (cmd,obs.replace('1.3]','1.4]'),end),(cmd,obs.replace('2200.01.03',''),end)]:
            with self.assertRaises(ValueError):
                run(*order)
        self.assertFalse(background('Undefined event target: ssx_cap'))

    def test_missing_or_duplicate_readout(self):
        rows=[(d,k,str(v)) for (d,k),v in scope_predictions().items()]
        self.assertEqual(check_scope(rows)['predictions'],53)
        for bad in [rows[:-1],rows+[rows[0]],rows[1:]+[(*rows[0][:2],'9')]]:
            with self.assertRaises(ValueError):
                check_scope(bad)

    def test_event_chain_isolation(self):
        a=Frame('country').enter('capital').save('home')
        b=a.event('capital')
        c=b.enter('country').event('country')
        self.assertEqual(c.resolve('fromfrom'),'country')
        self.assertEqual(c.resolve('from'),'capital')
        self.assertEqual(c.resolve('event_target:home'),'capital')
        self.assertIsNone(b.resolve('prev'))
        self.assertIsNone(Frame('country').resolve('event_target:home'))
        with self.assertRaises(ValueError):
            Snapshot({'country':{}},{},{}).matches([('untracked',[('always','yes')])],Frame('country'))

    def test_pair_identity_and_shape(self):
        a=dict(meta=dict(build='a',manifest='x',seed='s'),rows=[(1,'k','4.12689')])
        self.assertEqual(delta(a,a),[(1,'k',0)])
        for b in [dict(a,meta=dict(a['meta'],seed='q')),dict(a,rows=[]),
                  dict(a,rows=[(2,'k','4')]),dict(a,rows=[(1,'k','NaN')])]:
            with self.assertRaises(ValueError):
                delta(a,b)
