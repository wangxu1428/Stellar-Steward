import unittest
from . import lanes21 as l
from . import closures21


class LaneTests(unittest.TestCase):
    def test_single_lane_failures(self):
        graph={0:[(1,1),(1,2)],1:[(0,1),(2,1)],2:[],3:[(1,5)]}
        before=repr(graph)
        report=closures21.stress(graph,[({0,3},[2,2])])
        self.assertEqual(report,dict(closures=3,comparisons=6,changed=4,lost=2,
                                     detour=2,new_source=2,affected_closures=2))
        self.assertEqual(repr(graph),before)

    def test_precision(self):
        self.assertEqual(l._length('10.35258'),10352580)
        self.assertEqual(l._length('19.26667'),19266670)
        self.assertRaises(ValueError,l._length,'19.1234567')
        self.assertRaises(ValueError,l.reverse,{0:[(1,-1)],1:[]})

    def test_direction_and_closure(self):
        graph={0:[(2,3),(3,9)],1:[(2,3)],2:[(3,2)],3:[],4:[]}
        sites=[0,2,3,2,4]
        for yards,expected in [
                ({0,1},[(0,0),(3,0),(5,0),(3,0),None]),
                ({1},[None,(3,1),(5,1),(3,1),None]),
                (set(),[None]*5)]:
            shared=l.nearest(graph,yards,sites)
            self.assertEqual([shared[i] for i in sites],expected)
            self.assertEqual(l.screen(l.reverse(graph),yards,sites),expected)
        graph[2]=[]
        self.assertEqual(l.screen(l.reverse(graph),{0,1},[3]),[(9,0)])
        graph[1]=[(3,1)]
        self.assertEqual(l.screen(l.reverse(graph),{0,1},[3]),[(1,1)])
