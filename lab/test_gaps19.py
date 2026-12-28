import unittest

from . import gaps19 as gaps


def block(depth,name,body):
    tab='\t'*depth
    return f'{tab}{name}=\n{tab}{{\n{body}{tab}}}\n'


def colony(amount,previous=77):
    def growth(n):
        return (block(3,'growth_and_size','\t'*4+'month_start_size=200\n')
                +block(3,'species','\t'*4+'key=44\n')
                +block(3,'current_month_growth_details',
                       '\t'*4+'key="GROWTH_CAT_RESETTLE"\n'+'\t'*4+f'value={n}\n'))
    return (block(2,'last_month_growth_data',growth(previous))
            +block(2,'current_month_growth_data',growth(amount))
            +'\t'*2+f'num_pops={200+amount}\n')


class MigrationChecks(unittest.TestCase):
    def setUp(self):
        self.country=block(2,'owned_planets','\t'*3+'10 20\n')
        self.colonies={10:colony(-5),20:colony(5),30:colony(-5)}
        self.groups={100:('\t\tplanet=20\n'
                     +block(2,'key','\t'*3+'species=44\n'+'\t'*3+'category="civilian"\n')
                     +block(2,'current_month_growth_details',
                            '\t'*3+'key="GROWTH_CAT_RESETTLE"\n'+'\t'*3+'value=5\n'))}
        self.prices=dict(energy=100,unity=10,bulk=100,nomadic=-.35,ga=-1,floor=.1,exempt=['free'])

    def test_current_subtree_and_species(self):
        move=gaps.transfer(self.country,self.colonies,self.groups)
        self.assertEqual((move['incoming'],move['source_colony'],move['target_colony']),(5,10,20))
        self.groups[100]=self.groups[100].replace('species=44','species=45')
        self.assertIsNone(gaps.transfer(self.country,self.colonies,self.groups))

    def test_cannot_borrow_move_from_another_empire(self):
        self.colonies[10]=colony(-4)
        self.assertIsNone(gaps.transfer(self.country,self.colonies,self.groups))
        self.colonies[10]=colony(-5).replace('num_pops=195','num_pops=196')
        self.assertIsNone(gaps.transfer(self.country,self.colonies,self.groups))

    def test_nomad_fee_requires_joint_match(self):
        move=gaps.transfer(self.country,self.colonies,self.groups)
        cost=gaps.resettlement(move,['trait_nomadic'],[],True,self.prices)
        self.assertEqual(cost['expected'],dict(energy=-3.25,unity=-.325))
        self.assertIs(gaps.attribute(dict(energy=-3.25,unity=-.325),cost),cost)
        for partial in [dict(energy=-3.25),dict(energy=-3.25,unity=-.3)]:
            self.assertEqual(gaps.attribute(partial,cost)['kind'],'unresolved')
        self.assertIsNone(gaps.resettlement(move,[],[],True,self.prices))

    def test_drone_floor_and_exemption(self):
        move=dict(incoming=100,category='maintenance_drone')
        def cost(civics):
            return gaps.resettlement(move,['trait_hive_mind'],civics,False,self.prices)
        self.assertEqual(cost([])['expected'],dict(energy=-10,unity=-1))
        self.assertEqual(cost(['free'])['expected'],dict(energy=-10))
        move['incoming']=101
        self.assertIsNone(cost([]))


class QueueChecks(unittest.TestCase):
    def setUp(self):
        ship=(block(5,'orbitable','\t'*6+'starbase=70\n')
              +block(5,'ship_design_implementation','\t'*6+'design=123\n'))
        item=(''.join('\t'*4+k+'\n' for k in ('queue=8','paying_country=9','progress=1','progress_needed=60'))
              +block(4,'resources','\t'*5+'alloys=66.6\n')+block(4,'buildable_ship',ship))
        queue=('\t'*4+'owner=9\n'+'\t'*4+'type=ships\n'+block(4,'items','\t'*5+'20\n')
               +block(4,'location','\t'*5+'id=45\n'))
        self.index=dict(items={20:item},queues={8:queue},designs={123:'\t\tship_size="corvette"\n'},
                        starbases={70:'\t'*3+'shipyard_build_queue=8\n'+'\t'*3+'station=45\n'})

    def test_queue_provenance_and_same_price_old_item(self):
        cost=gaps.ship_order(9,self.index)
        self.assertEqual(cost['expected'],{'alloys':-66.6})
        self.assertFalse(cost['evidence']['paid_at_observed'])
        self.assertIsNone(gaps.ship_order(99,self.index))
        self.index['items'][20]=self.index['items'][20].replace('progress=1','progress=17.6')
        self.assertIsNone(gaps.ship_order(9,self.index))

    def test_queue_owner_or_item_mismatch(self):
        q=self.index['queues'][8]
        for bad in [q.replace('owner=9','owner=12'),q.replace('20','25')]:
            self.index['queues'][8]=bad
            self.assertIsNone(gaps.ship_order(9,self.index))


class EnvoyChecks(unittest.TestCase):
    def setUp(self):
        self.country=('\t\tnext_election="2210.01.01"\n'
                      +block(2,'ethos','\t'*3+'"ethic_fanatic_egalitarian"\n')
                      +block(2,'flags','\t'*3+'election_under_way=100\n'
                             +block(3,'recent_envoy_event','\t'*4+'flag_date=100\n'+'\t'*4+'flag_days=5399\n')))
        self.leader='\t\tclass="envoy"\n\t\tcountry=12\n\t\trecruitment_date="2210.01.02"\n'

    def test_flag_only_circumstantial(self):
        candidate=gaps.envoy(12,self.country,{99:self.leader},{},552)
        self.assertEqual(candidate['strength'],'circumstantial_only')
        self.assertFalse(candidate['evidence']['choice_observed'])
        self.assertEqual(gaps.attribute({'influence':-30},None)['kind'],'unresolved')

    def test_wrong_date_leader_or_competing_claim(self):
        for leader in (self.leader.replace('12','13'),self.leader.replace('2210','2209')):
            self.assertIsNone(gaps.envoy(12,self.country,{99:leader},{},552))
        self.assertIsNone(gaps.envoy(12,self.country.replace('flag_date=100','flag_date=99'),
                                     {99:self.leader},{},552))
        systems={7:block(2,'claims','\t'*4+'owner=12\n\t\t\t\tdate="2210.01.01"\n\t\t\t\tclaims=1\n')}
        self.assertIsNone(gaps.envoy(12,self.country,{99:self.leader},systems,552))


if __name__=='__main__':
    unittest.main()
