import copy
import unittest

from .bridge44 import BINDING,BUILD,advise,compare_country,decode,live_advice,packet,units
from .observer import RESOURCES
from research.receipts44 import OriginalOrder, monthly_preview


def frame():
    rows={k:dict(stock=20,net=4,revenue=6,expenses=2) for k in RESOURCES}
    rows['alloys']=dict(stock=1,net=-2.00001,revenue=1,expenses=3.00001)
    f=packet(dict(date='2200.01.01',resources=rows,meta=dict(size=50,colonies=1)),1)
    return dict(BINDING,status='ok',result_scope='singleplayer',protocol_version=1,
                game_date=f['date'],data=dict(f['data'],build_id=BUILD))


class Reader(unittest.TestCase):
    def test_passive_live_session(self):
        f=dict(frame(),revision=3)
        f['data'].update(session_generation='4')
        def info(**fields):
            return dict(f,data=dict(build_id=BUILD,is_human_controlled=False,session_generation='4',**fields))
        state=info(is_multiplayer=False,writer_resumed=False,writes_allowed=True,
                   operation_count=0,more_operations=False)
        flags=('research_hold construction_hold colonization_hold colonizer_build_hold expansion_hold '
               'exploration_hold special_expansion_hold native_ai_suppressed military ship_construction '
               'army_combat army_recruitment army_transport event_resolution diplomacy object_overrides')
        identity=info(mode='native',bound=True,managed_actions=[],full_strategy={'active':False},
                      **dict.fromkeys(flags.split(),False))
        obj=dict(frames=[f],identity=identity,session=state,after=copy.deepcopy(state))
        observed=live_advice(obj,BINDING)
        self.assertTrue(observed['upstream_writes_allowed'])
        for section,changes in [('identity',dict(is_human_controlled=True)),('identity',dict(military=True)),
                                ('identity',dict(native_ai_suppressed=True)),('session',dict(operation_count=1)),
                                ('after',dict(writer_resumed=True)),('after',dict(session_generation='5')),
                                ('after',dict(is_multiplayer=True)),('identity',dict(full_strategy={'active':True}))]:
            mutated=copy.deepcopy(obj)
            mutated[section]['data'].update(changes)
            with self.assertRaises(ValueError):
                live_advice(mutated,BINDING)
        country=dict(player=False,country_id=0,budget_residuals={},authority='test',origin='test',
                     empire_size=50,colonies=1)
        for k in ('revenue','net','expenses','stock'):
            country['income' if k=='revenue' else k]={r:v[k] for r,v in observed['observed'].items()}
        save=dict(countries=[country],sha256='test',date=f['game_date'])
        self.assertTrue(compare_country(observed,save,0)['exact'])
        country['stock']['energy']+=0.00001
        check=compare_country(observed,save,0)
        self.assertEqual(check['checked'],58)
        self.assertFalse(check['exact'])
        self.assertEqual([e['field'] for e in check['differences']],['energy.stock'])
        country['player']=True
        with self.assertRaises(ValueError):
            compare_country(observed,save,0)

    def test_native_pagination(self):
        f=frame()
        data=f['data']
        n=len(data['resources'])
        data.update(raw_scale=100000,total_count=n,returned_count=n,offset=0,has_more=False)
        self.assertEqual(data['page']['total_entries'],n)
        self.assertEqual(len(decode(f,BINDING)['resources']),n)
        for key in ('total_count','returned_count','offset','raw_scale'):
            with self.subTest(key=key),self.assertRaises(ValueError):
                decode(dict(f,data=dict(data,**{key:1})),BINDING)
        for page in (dict(total_count=1),dict(total_entries=n+1),dict(next_offset=n)):
            with self.assertRaises(ValueError):
                decode(dict(f,data=dict(data,page=dict(data['page'],**page))),BINDING)

    def test_fixed_point(self):
        for x in ('0.00001',1e-5,0.00001):
            self.assertEqual(units(x),1)
        for x in (None,True,1e-6,'1e-5',float('inf'),float('nan'),'1.000001'):
            with self.assertRaises(ValueError):
                units(x)

    def test_records_table_preserves_fields(self):
        f=frame()
        before=decode(f,BINDING)
        rows=f['data']['resources']
        fields=list(reversed(rows[0]))
        f['data']['resources']=dict(table=1,fields=fields,rows=[[r[x] for x in fields] for r in rows])
        self.assertEqual(before,decode(f,BINDING))
        fields[0]=fields[-1]
        with self.assertRaises(ValueError):
            decode(f,BINDING)

    def test_wrong_game_or_incomplete_source(self):
        for k,v in [('player_id','other'),('result_scope','multiplayer'),('mixed_dates',True),
                    ('country_id',False),('game_date','2201.02.31'),('status','denied')]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                decode(dict(frame(),**{k:v}),BINDING)
        for mutate in (lambda d:d.update(build_id='other'),lambda d:d.update(resource_rows_complete=False),
                       lambda d:d['page'].update(has_more=True),lambda d:d['page'].update(offset=1),
                       lambda d:d['resources'][0].update(stockpile_raw=None),
                       lambda d:d['resources'][0].update(monthly_net=0),
                       lambda d:d['resources'][0].update(resource_key='alloys')):
            r=frame()
            mutate(r['data'])
            with self.assertRaises(ValueError):
                decode(r,BINDING)

    def test_watch_is_not_a_trade(self):
        r=decode(frame(),BINDING)
        old=copy.deepcopy(r)
        advice=advise([r])
        self.assertEqual(r,old)
        self.assertEqual(advice['watch'][0]['cover_next_tick'],1.00001)
        self.assertEqual(advice['projected_stock']['alloys'],0)
        self.assertEqual(advice['next_flow']['alloys'],-2.00001)
        self.assertEqual(advice['watch'][0]['months_to_zero'],1)
        self.assertTrue(advice['recommendations_only'])
        self.assertIsNone(advice['market_quote'])


class Receipt(unittest.TestCase):
    def test_quantity_does_not_erase_price(self):
        t=dict(direction='buy',resource_key='alloys',trade_id=9,price=41)
        self.assertEqual(monthly_preview(t,4)['limit'],41)
        self.assertEqual(monthly_preview(t,4,price=37)['limit'],37)
        self.assertEqual(monthly_preview(t,0)['review'],'cancel')
        for v in (0,-1,False,None):
            with self.assertRaises(ValueError):
                monthly_preview(dict(t,price=v),3)
        self.assertEqual(t['price'],41)

    def test_reordered_duplicate_and_missing_cost(self):
        order=OriginalOrder('a',0,'id')
        def update(i,**facts):
            return order.ingest('a',0,i,'id',facts)
        self.assertFalse(update(2,queued=True)['payment_evidence'])
        self.assertFalse(update(1,submitted=True)['completion_evidence'])
        for seq in (3,3,4):
            v=update(seq,charge_raw={'alloys':45},charge_confirmed=True)
            self.assertEqual(v['charge_raw'],{'alloys':45})
        self.assertEqual(v['observations'],4)
        self.assertFalse(v['delivery_evidence'])
        self.assertFalse(update(5,delivery_confirmed=True)['completion_evidence'])
        self.assertFalse(update(6,completion_confirmed=True)['review_required'])
        self.assertTrue(update(7,history_gap=True)['review_required'])
        with self.assertRaises(ValueError):
            update(1,submitted=False)

    def test_bad_join(self):
        order=OriginalOrder('a',0,'id')
        for tag,country,k in [('b',0,'id'),('a',1,'id'),('a',0,'other')]:
            with self.assertRaises(ValueError):
                order.ingest(tag,country,1,k,{})
        self.assertFalse(order.review()['retry_automatically'])
        self.assertEqual(order.review()['observations'],0)

    def test_conflicting_amount_is_not_a_second_charge(self):
        order=OriginalOrder('a',0,'id')
        for i in (1,2):
            v=order.ingest('a',0,i,'id',dict(charge_raw={'energy':i},charge_confirmed=True))
        self.assertTrue(v['review_required'])
        self.assertIsNone(v['charge_raw'])
