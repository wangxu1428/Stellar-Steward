import unittest
import numpy as np
from .propagate22 import Board
from .test_linked22 import fixture
from .linked22 import Planner,Cache


class Events(unittest.TestCase):
    def setUp(self):
        self.x=fixture(3)
        self.x['buy'][0,3]=0
        self.groups={'local':([0,1,2],self.x),'other':([3,4,5],fixture(3))}
        self.b=Board(self.groups)

    def test_masks_and_rollback(self):
        rev,c=self.b.apply(0,quotes=[('local','buy','alloys',8500)])
        self.assertEqual(set(c),{'local'})
        self.assertEqual(c['local']['orders'],2)
        self.assertEqual(c['local']['flow'],0)
        self.assertEqual(self.b._groups['local']._state['buy'][0,3],0)
        self.assertRaises(ValueError,self.b.apply,0,changes={2:{'target':[0]}})
        old=self.b.read(1)
        changes={1:{'jobs':[0,0,0]},4:{'target':[8]}}
        self.assertRaises(ValueError,self.b.apply,rev,changes=changes)
        self.assertEqual(self.b.read(1),old)
        self.assertRaises(ValueError,self.b.apply,rev,
            quotes=[(None,'sell','alloys',10),('local','sell','alloys',20)])
        rev,c=self.b.apply(rev,changes={4:{'yard':[0,0,0,0]}},
                           quotes=[(None,'sell','alloys',1500)])
        self.assertEqual(rev,2)
        self.assertEqual(set(c),{'local','other'})
        self.assertEqual(c['other']['reinforce'],1)
        self.assertEqual(c['local']['reinforce'],0)
        self.assertEqual(self.b.read(4)[1]['proposal']['hulls'],0)

    def test_build_or_fail(self):
        x=fixture(1)
        x['stock'][0]=[900000,600000,100000,120000,100000,400000]
        x['jobs'][0]=[1,0,0]
        x['net'][0]=[12000,6000,0,0,0,4000]
        x['demand'][0]=[7000,0,0]
        x['cap'][0]=0
        c=Cache(Planner(),[0],x)
        self.assertEqual(c.decision(0)['proposal']['build'],'forge')
        x['sites'][0]=0
        c.update([0],x)
        self.assertEqual(c.decision(0)['first_gap'],18)
        self.assertIsNone(c.decision(0)['proposal'])
        x['jobs'][0]=[1,0,1]
        c.update([0],x)
        self.assertEqual(c.decision(0)['proposal']['job'],'forge')
        self.assertEqual(c.decision(0)['proposal']['build'],'hold')

    def test_duplicate(self):
        self.assertRaises(ValueError,Board,dict(self.groups,extra=([2,3,4],fixture(3))))
