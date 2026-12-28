import unittest
from . import ledger25, calibrate25


class Handoff(unittest.TestCase):
    def test_flag_pair(self):
        name='sst25_forge_cross'
        a=dict(planet_id=1,intent=[name])
        b=dict(planet_id=2,intent=['sst25_source'])
        row=dict(investment=dict(flags=[name,'sst25_taken']),jobs=dict(planets=[a,b]))
        self.assertEqual(ledger25._match(row,name),(a,b))
        with self.assertRaises(ValueError):
            ledger25._match(row,'hold')
        b['intent']=[]
        with self.assertRaises(ValueError):
            ledger25._match(row,name)
        a['intent'].append('sst25_source')
        with self.assertRaises(ValueError):
            ledger25._match(row,name)

    def test_matched_queue_requires_planet_and_building(self):
        p=dict(planet_id=3,subject='lab',id=19,queue_type='planet')
        r=dict(queues=dict(projects=[p]))
        self.assertEqual(ledger25._queue(r,3,'lab'),{19})
        self.assertEqual(ledger25._queue(r,1,'lab'),set())
        self.assertEqual(ledger25._queue(r,3,'forge'),set())
        r['queues']['projects']=None
        self.assertIsNone(ledger25._queue(r,3,'lab'))

    def test_no_false_confidence_from_no_orders(self):
        rows=[dict(month=i,country=1,destination=2,choice='sst25_forge_build',new_queue=[])
              for i in (1,2,120,121,160,161)]
        self.assertFalse(calibrate25.reminders(rows)['enabled'])
        for i in (0,2,4):
            rows[i]['new_queue']=[i]
        self.assertTrue(calibrate25.reminders(rows)['enabled'])
        rows[-1]['new_queue']=[123]
        self.assertFalse(calibrate25.reminders(rows)['enabled'])

    def test_fail_closed(self):
        metric=dict(ledger_mismatch=0)
        robust=dict(train_months=120,validation_months=40,holdout=metric,
                    passed_holdout_gate=False,policy={'gpu18':{'energy':'trend18'}})
        summary=dict(build='4.6.2',last='2220.01.01',holdout_months=80,robust=robust)
        chosen=calibrate25.freeze(summary)
        self.assertEqual(chosen['policy']['gpu18']['energy'],'opening')
        history=[{'resources':{'energy':{'net':4}}}]
        self.assertEqual(calibrate25.forecast(chosen,'gpu18',history),{'energy':4})
        metric['ledger_mismatch']=1
        with self.assertRaises(ValueError):
            calibrate25.freeze(summary)
