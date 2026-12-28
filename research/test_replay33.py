import unittest
import numpy as np
from . import search33 as search,demos33 as human,verify33
from .test_dynamic28 import FIT
from lab.monitor33 import evaluate


class Tests(unittest.TestCase):
    def test_incomplete_or_inferred(self):
        step=dict(date='2200.02.30',locator='3m',options=['a','b'],chosen='b',
                  observed=dict(stocks={'energy':110}),inference='future',after='outcome',execution='observed')
        game=dict(game_id='1',lineage_id='lineage',source_url='https://example.org/x',
                  source_kind='video',version='4.6',steps=[step])
        rows,weak=human.intake([game,dict(game,game_id='2',steps=[dict(step,execution='inferred')])])
        self.assertEqual(len(rows),1)
        self.assertEqual(len(weak),1)
        self.assertNotIn('outcome',str(rows[0]['inputs']))
        self.assertNotIn('future',str(rows[0]['inputs']))
        with self.assertRaises(ValueError):
            human.intake([game,dict(game,game_id='2',lineage_id='wrong')])
        for patch in [dict(chosen='hidden'),dict(options=None),dict(observed={'future':1})]:
            self.assertFalse(human.intake([dict(game,steps=[dict(step,**patch)])])[0])

    def test_search(self):
        sim=search.sim
        case=sim.prepare(FIT,18,232,True)
        expected,h=search.project(case,FIT,6,882)
        actual=search.e.replay(case,h)
        for a,b in zip(expected,actual):
            np.testing.assert_array_equal(a,b)
        s,t,ts=case
        different=t._replace(menus=t.menus.copy(),onset=t.onset+20,duration=t.duration+10)
        different.menus[1:]=31
        x,y=[search.decide(sim.see(s,u,0,0),0,ts,FIT,6,882) for u in (t,different)]
        np.testing.assert_array_equal(x,y)

    def test_paired(self):
        x=np.ones(144,bool)
        self.assertFalse(verify33.comparison(x,x)['passes'])
        self.assertTrue(verify33.comparison(x,~x)['passes'])
        self.assertFalse(verify33.comparison(x,np.arange(144)<48)['passes'])

    def test_monitor(self):
        def row(i,model):
            scores=dict(model=dict(n=192,success=model),
                  rules={k:dict(n=192,success=10) for k in ['forecast','balance','reactive']})
            return dict(index=i,blind={k:dict(seed=94000000+2*i+j,hard=bool(j),trained=scores,
                base=dict(n=192,success=0),gains=model,losses=0,unique=0)
                for j,k in enumerate(['fit','test'])})
        items=[row(i,150) for i in [2,10,50]]
        self.assertEqual(evaluate(items)['first_signal'],50)
        self.assertIsNone(evaluate(items[:2])['first_signal'])
        self.assertIsNone(evaluate([*items[:2],row(50,9)])['first_signal'])
        self.assertIsNone(evaluate([row(i,11) for i in range(3)])['first_signal'])
        self.assertFalse(evaluate(items)['l2_candidates'])
        with self.assertRaises(ValueError):
            evaluate([items[0],items[0]])
