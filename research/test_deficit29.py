import unittest
from .deficit29 import delta,Pulse,project,RESOURCES


class Recovery(unittest.TestCase):
    def test_actual_progress(self):
        self.assertEqual(project('alloys',[Pulse(9,13.2,3.3)]*6)['path'],[10,5,0])
        self.assertEqual(project('alloys',[Pulse(1,8,10)]*16)['path'],list(range(14,-1,-1)))

    def test_edge_cases(self):
        self.assertEqual(delta(Pulse(0,10,10)),-5)
        self.assertEqual(delta(Pulse(0,9,10)),1)
        self.assertEqual(delta(Pulse(0,0,10)),5)
        self.assertEqual(delta(Pulse(1,0,10)),-1)
        with self.assertRaises(ValueError):
            project('unity',[])
        with self.assertRaises(ValueError):
            delta(Pulse(-1,10,10))

    def test_control_window(self):
        for name in RESOURCES:
            early=project(name,[Pulse(0,9,10)]*9+[Pulse(4,10,10)]*5)
            self.assertTrue(early['at_zero'])
            self.assertFalse(early['crossed_first'])
            self.assertTrue(project(name,[Pulse(0,9,10)]*10)['crossed_first'])
            self.assertTrue(project(name,[Pulse(0,1,10)]*17)['default'])
