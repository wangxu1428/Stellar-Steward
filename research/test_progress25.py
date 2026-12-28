import unittest
from decimal import Decimal as D
from . import progress25 as p


class Progress(unittest.TestCase):
    def test_faster_build(self):
        before=(D('1.2'),D(360))
        now=(D('37.2'),D(360))
        self.assertEqual(p.predict(before,now),((D('67.2'),11),(D('73.2'),9)))
        self.assertEqual(p.predict(None,now)[1],(D('67.2'),11))
        self.assertEqual(p.predict((D(1),D(400)),now)[1],(D('67.2'),11))

    def test_unconfirmed_disappearance(self):
        def row(active,installed):
            q=dict(kind='planet_building',subject='building_foundry_1',planet_id=2,state='active',
                   queue=7,id=4,progress=355,needed=360)
            site=dict(planet_id=2,sites={'building_foundry_1':installed})
            return dict(rows={'a':dict(queues=dict(projects=[q] if active else []),
                                       jobs=dict(planets=[site]))})
        unknown=p.evaluate(dict(months=[row(True,0),row(False,0)]))
        self.assertEqual(unknown['stats'],{'unresolved':1})
        completed=p.evaluate(dict(months=[row(True,0),row(False,1)]))
        self.assertEqual(completed['stats']['installed'],1)
        self.assertEqual(completed['stats']['adaptive_failed'],0)
