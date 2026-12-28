import unittest
from .actual24 import capacity, ready, activity, inputs
from lab import test_queues24 as q
from lab.queues24 import read


class ActualTests(unittest.TestCase):
    def test_jobs_and_builds_cannot_borrow_another_colony(self):
        worker = dict(planet_id=8,by_kind={},civilian=205,reported_civilian=199,jobs=[None,0,0])
        mine = dict(planet_id=11,by_kind={},civilian=0,reported_civilian=0,jobs=[0,4,0])
        row = dict(jobs=dict(planets=[worker,mine]),
                   queues=dict(projects=[dict(planet_id=8,queue_type='planet')]))
        self.assertEqual(capacity(row), ([1,0,0],[0,0],8))
        worker['by_kind']['maintenance_drone'] = {}
        self.assertEqual(capacity(row), ([0,0,0],[0,0],-1))

    def test_place_and_generation(self):
        key,body = q.queue(1,[4])
        body = body.replace('type=ships','type=planet') + (
            '\t\t\t\tlocation=\n\t\t\t\t{\n\t\t\t\t\ttype=2\n'
            '\t\t\t\t\tid=220\n\t\t\t\t}\n')
        result = read(q.save([(key,body)],[q.item(4,1,19,'district')]),[7])
        self.assertEqual(result[7]['projects'][0]['planet_id'],220)

    def test_fleet_readiness_and_events(self):
        f = dict(system=1,state='move_idle',ships={'31':'2200.01.02'})
        data = dict(fleets={'1':f,'2':dict(f,state='moving'),'3':dict(f,system=None)})
        self.assertEqual(ready(data),1)
        _, counts = activity('SSTFLEET24|2200.01.03|enter|a|b|c\n'
                             'SSTFLEET24|2200.01.03|auto|a|b|c')
        self.assertEqual((counts['auto'],counts['enter']),(1,1))
        with self.assertRaises(ValueError):
            activity('SSTFLEET24|2215.01.03|auto|a|b|c')
