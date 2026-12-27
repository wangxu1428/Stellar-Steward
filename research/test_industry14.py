"""Deterministic offline schedule checks. No optional CUDA dependency."""
import json
import random
import unittest

import numpy as np

if __package__:
    from . import industry14 as m
else:
    import industry14 as m


def inputs():
    x=m.example(12)
    x.update(stock=[1000000]*7,income=[0]*7,open=[1,1,1],idle_pops=400,
             build_months=[2,3,4],ship_cost=[0,0,0,50000,0,0,0],
             ship_upkeep=[0,1000,0,0,0,0,0],slots=2,build_days=30,
             queue_days=0,travel_days=0,science_target=[0]*3,
             science_income=[0]*3,lab_science=[1000,2000,3000])
    return x


def plan(**kw):
    assert not set(kw)-set(m.PLAN)
    return {**dict(zip(m.PLAN,m._NONE)),**kw}


class Industry(unittest.TestCase):
    def test_idle_groups_vacancies_and_reservations(self):
        s=inputs()
        s['idle_pops']=199
        for p,reason in [(plan(mine_now=1,lab_start=5),'labor'),
                         (plan(mine_now=2),'vacancies'),(plan(mine_start=0,forge_start=2),'labor')]:
            self.assertEqual(m.evaluate(s,p)['blocked'],reason)
        row=m.evaluate(s,plan(lab_now=1))
        self.assertEqual((row['workers'],row['free_pops']),(100,99))
        self.assertEqual(row['science'],[12000,24000,36000])

    def test_build_queue_and_unlock(self):
        s=inputs()
        p=plan(mine_start=0,forge_start=1)
        self.assertEqual(m.evaluate(s,p)['blocked'],'overlapping_builds')
        p['forge_start']=2
        self.assertTrue(m.evaluate(s,p)['feasible'])
        s['build_slots']=1
        self.assertEqual(m.evaluate(s,p)['blocked'],'building_slots')
        s['sites'][0]=0
        self.assertEqual(m.evaluate(s,p)['blocked'],'site')
        self.assertEqual(m.evaluate(s,plan(lab_start=8))['blocked'],'no_productive_month')

    def test_productive_month_after_completion(self):
        s=inputs()
        p=plan(lab_start=0,mine_start=4)
        row=m.ledger(s,p)
        self.assertEqual(row['science'],[8000,16000,24000])
        self.assertEqual(row['projects'][0]['first_income'],5)
        self.assertEqual(row['ledger'][4]['science'],[0]*3)
        self.assertEqual(row['ledger'][5]['science'],[1000,2000,3000])
        self.assertEqual(row['ledger'][4]['operating_net'][1],0)
        self.assertEqual(row['ledger'][5]['operating_net'][1],-2500)
        self.assertEqual(row['ledger'][6]['operating_net'][0],0)
        self.assertEqual(row['ledger'][7]['operating_net'][0],8000)
        self.assertEqual(row['end'][0],1000000-400000-300000+6*8000)
        self.assertEqual(row['end'][6],1000000-8*1500)

    def test_no_credit_and_joint_debit(self):
        s=inputs()
        s['stock'][0]=399999
        s['income'][0]=100000
        row=m.ledger(s,plan(forge_start=0))
        self.assertEqual((row['failure_month'],row['failure_resource'],row['shortfall']),(0,'M',1))
        self.assertEqual(len(row['ledger']),1)
        self.assertFalse(row['ledger'][0]['funded'])
        self.assertNotIn('end',row)
        self.assertTrue(m.evaluate(s,plan(forge_start=1))['feasible'])
        s['ship_cost'][0]=100000
        s['stock'][0]=499999
        p=plan(forge_start=0,ships=1,batch=1,ship_start=0)
        self.assertEqual(m.ledger(s,p)['ledger'][0]['due'][0],500000)
        self.assertEqual(m.evaluate(s,p)['shortfall'],1)
        s['stock'][0]+=1
        self.assertTrue(m.evaluate(s,p)['feasible'])

    def test_deficit_precedes_future_recovery(self):
        s=inputs()
        s['stock'][0]=300005
        s['income'][0]=-5
        row=m.ledger(s,plan(mine_start=0))
        self.assertEqual((row['failure_month'],row['shortfall']),(2,5))
        self.assertEqual(len(row['ledger']),3)
        self.assertFalse(row['feasible'])

    def test_launch_billing_and_reusable_lanes(self):
        s=inputs()
        s.update(queue_days=1,travel_days=30)
        p=plan(ship_start=1,batch=2,ships=3)
        row=m.ledger(s,p)
        self.assertEqual(row['ship_schedule']['last_arrival_day'],120)
        self.assertEqual(row['ship_schedule']['upkeep'][1],29000)
        self.assertEqual([q['ships_requested'] for q in row['ledger'][:4]],[0,2,1,0])
        self.assertEqual([q['ship_upkeep'][1] for q in row['ledger'][:5]],[0,0,0,2000,3000])
        self.assertEqual(row['minimum'][3],850000)
        for t in row['ledger']:
            self.assertEqual(t['after_due'],[a+b-c-d for a,b,c,d in zip(
                t['opening'],t['operating_net'],t['ship_upkeep'],t['due'])])

    def test_deadline_day_and_partial_batch(self):
        s=inputs()
        s.update(build_days=31,travel_days=269)
        p=plan(ships=3,batch=2,ship_start=0)
        row=m.evaluate(s,p)
        self.assertEqual(row['ship_schedule']['last_arrival_day'],360)
        self.assertEqual(row['ship_schedule']['upkeep'][1],31000)
        self.assertEqual(row['ship_schedule']['last_batch'],1)
        s['travel_days']+=1
        self.assertEqual(m.evaluate(s,p)['blocked'],'late_arrival')
        s.update(build_days=1,travel_days=0)
        self.assertEqual(m.evaluate(s,plan(ships=1,batch=1,ship_start=0))['end'][1],988000)

    def test_ship_constraints(self):
        p=plan(ships=3,batch=2,ship_start=0)
        for key,n,reason in [('slots',1,'lanes'),('cap_room',5,'naval_capacity'),
                             ('queue_days',1,'queue_busy'),('ship_unlock_month',1,'hull_unavailable')]:
            s=inputs()
            s[key]=n
            self.assertEqual(m.evaluate(s,p)['blocked'],reason)
        s=inputs()
        s['queue_days']=31
        s['ship_unlock_month']=4
        self.assertEqual(m.run(33,scenario=s)['limits']['earliest_start'],4)

    def test_empty_feasible_set_and_unmet_goals(self):
        s=inputs()
        s.update(slots=0,idle_pops=0)
        s['stock'][6]=0
        s['income'][6]=-1
        row=m.run(32,scenario=s)
        self.assertEqual(row['unique_plans'],1)
        self.assertEqual(row['failure_counts']['G'],32)
        self.assertEqual(row['status'],'no_solvent_sample')
        self.assertIsNone(row['recommendation'])
        self.assertEqual(row['errors'],0)
        s['income'][6]=0
        row=m.run(32,scenario=s)
        self.assertEqual(row['status'],'solvent_but_goals_missed')
        self.assertFalse(row['recommendation']['goals_met'])
        self.assertEqual(row['recommendation']['hull_gap'],3)

    def test_ranking_does_not_convert_fleet_power(self):
        s=inputs()
        s.update(science_target=[12000,24000,36000],idle_pops=100)
        # A fully met research threshold beats one additional hull once the
        # explicit minimum of three is met. Before that minimum, ships win.
        plans=np.asarray([list(plan(lab_now=1,ships=3,batch=2,ship_start=0).values()),
                          list(plan(ships=4,batch=2,ship_start=0).values())],dtype=np.int64)
        out=m._batch(s,plans)
        self.assertEqual(m._rank(s,out),(0,1))
        s['min_ships']=4
        self.assertEqual(m._rank(s,out),(1,0))

    def test_sampled_cpu_against_independent_event_queues(self):
        rng=random.Random(57)
        for i in range(12):
            s=inputs()
            s.update(months=rng.randint(12,50),queue_days=rng.randint(0,90),
                     travel_days=rng.randint(0,120),build_days=rng.randint(1,120),
                     slots=rng.randint(1,5),cap_room=rng.randint(1,46),
                     stock=[rng.randint(0,600000) for _ in range(7)],
                     income=[rng.randint(-20000,20000) for _ in range(7)],
                     ship_upkeep=[rng.randint(0,2000) for _ in range(7)])
            plans=m._candidates(s,48,i)
            out=m._batch(s,plans)
            np.testing.assert_array_equal(out,np.stack([m._reference(s,p) for p in plans]))

    def test_deterministic_thousands_with_json_roundtrip(self):
        a=m.run(4096)
        b=m.run(4096,scenario=json.loads(json.dumps(a['scenario'])))
        self.assertEqual(a['errors'],0)
        self.assertEqual(a['device'],'CPU')
        self.assertEqual(a['compared_fields'],0)
        self.assertTrue(a['assumed_example'])
        self.assertFalse(b['assumed_example'])
        self.assertGreater(a['unique_plans'],3000)
        self.assertGreater(a['meeting_goals'],0)
        self.assertEqual(a['feasible']+sum(a['failure_counts'].values()),4096)
        self.assertEqual(a['recommendation'],b['recommendation'])
        self.assertEqual(m.evaluate(a['scenario'],a['recommendation']['plan']),a['recommendation'])
        self.assertEqual(m.run(64,scenario=m.example(600))['errors'],0)
        json.dumps(a,allow_nan=False)

    def test_invalid_inputs_rejected(self):
        for key,value in [('income',[0]*6),('idle_pops',-1),('ship_cost',[0]*7),
                          ('build_days',True),('months',601),('slots',1.5),('stock',[10**20]*7),
                          ('planet_power',700000),('sites',[1,2,0])]:
            s=inputs()
            s[key]=value
            with self.assertRaises(ValueError):
                m.run(2,scenario=s)
        with self.assertRaises(ValueError):
            m.run(0)
        with self.assertRaises(ValueError):
            m.run(4,scenario={'months':120})
        with self.assertRaises(ValueError):
            m.evaluate(inputs(),{'ships':2})


if __name__=='__main__':
    unittest.main()
