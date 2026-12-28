"""Synthetic calendar, leakage and probe checks. No game files required."""
from copy import deepcopy
import unittest

from lab import drift17, reconcile, sensors17, program
from lab.test_reconcile import sample


class HistoricalForecastTests(unittest.TestCase):
    def setUp(self):
        self.frames=[sample(i*30) for i in range(5)]
        for i,f in enumerate(self.frames):
            earned=[10,12,15,1,1][i]
            spent=[10,11,10,50,30][i]
            f['resources']['energy'].update(net=earned-spent,revenue=earned,expenses=spent)
        self.base=reconcile.freeze_prediction(self.frames[2],run_id='case',deltas={'energy':-95})

    def test_consensus_and_one_time_charge(self):
        before=deepcopy(self.frames)
        original=deepcopy(self.base)
        p=drift17.forecast(self.frames[:3],self.base)
        self.assertEqual(p['expected']['energy'],-93)
        self.assertEqual(self.base,original)
        self.assertEqual(self.frames,before)
        self.assertEqual(p,reconcile.freeze_prediction(self.frames[2],run_id='case',deltas={'energy':-93.0}))
        self.assertEqual(drift17.correction([dict(revenue=7,expenses=n) for n in [1,3,8]]),-2)
        self.assertEqual(drift17.correction([dict(revenue=n,expenses=3) for n in [1,90,1]]),0)

    def test_future_outcome_cannot_change_seal(self):
        p=drift17.forecast(self.frames[:3],self.base)
        self.frames[3]['resources']['energy'].update(net=999,revenue=999,stock=999)
        self.assertEqual(drift17.forecast(self.frames[:3],self.base),p)
        with self.assertRaises(ValueError):
            drift17.forecast(self.frames[:4],self.base)
        self.base['expected']['energy']=0
        with self.assertRaises(ValueError):
            drift17.forecast(self.frames[:3],self.base)

    def test_initial_and_partial_months(self):
        for end in (1,2):
            base=reconcile.freeze_prediction(self.frames[end-1],run_id='case')
            self.assertEqual(drift17.forecast(self.frames[:end],base),base)
        frames=[sample(10,source='start'),*self.frames[1:3]]
        self.assertEqual(drift17.forecast(frames,self.base),self.base)
        bad=[self.frames[0],self.frames[2]]
        with self.assertRaises(ValueError):
            drift17.forecast(bad,self.base)

    def test_invalid_measurement(self):
        for bad in ([],[dict(revenue=True,expenses=0)],[dict(revenue=float('nan'),expenses=0)]):
            with self.assertRaises(ValueError):
                drift17.correction(bad)


class SensorTests(unittest.TestCase):
    def trace(self):
        rows=[]
        for day in (0,29,30):
            prefix='SSTSENSE|1|demo|'+program.date(day)+'|'
            rows.append(prefix+'BEGIN')
            for group,fields in sensors17._definitions().items():
                for i in range(0,len(fields),6):
                    rows.append(prefix+group+str(i)+'|1'*min(6,len(fields)-i))
            rows.append(prefix+'END')
        return '\n'.join(rows)

    def test_calendar_source_and_multiplicity(self):
        data=self.trace()
        frames=sensors17.parse_sensors(data,'demo',0,30)
        self.assertEqual([f['date'] for f in frames],['2200.01.01','2200.01.30','2200.02.01'])
        self.assertEqual(frames[-1]['colonies'][0]['pop_amount'],1)
        for bad in (data.replace('demo','other',1),data.replace('country0|1','country0|2',1),
                    data.replace('colony0|1','colony0|bad',1),data.replace('2200.01.01','2200.01.02',1),
                    data.rsplit('\n',1)[0],data+'\n'+data):
            with self.assertRaises(ValueError):
                sensors17.parse_sensors(bad,'demo',0,30)

    def test_isolated_short_sensor_probe(self):
        files=sensors17.sensor_files('demo',0,360)
        events=files['events/sstlab_sensors.txt']
        self.assertIn('has_country_flag = sstlab_observed',events)
        self.assertEqual(events.count('days_passed = '),25)
        self.assertNotRegex(events,r'add_resource|set_variable|set_country_flag|create_pop')
        with self.assertRaises(ValueError):
            sensors17.sensor_files('demo',0,361)
