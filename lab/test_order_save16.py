"""Synthetic 4.6 save fragments, without game files or player data."""
import unittest

from lab import order_save16 as orders


class Evidence(unittest.TestCase):
    def test_seat_requires_two_way_link_and_active_trait(self):
        leader={9: '\t\tcountry=0\n\t\ttraits="trait_ruler_space_miner"\n'
                   '\t\tcouncil_location=\n\t\t{\n\t\t\ttype=council_position\n\t\t\tid=7\n\t\t}'}
        seat={7: '\t\t\tleader=9\n\t\t\tcountry=0\n\t\t\ttype="councilor_research"'}
        self.assertEqual(orders._miners(seat,leader,0),1)
        self.assertEqual(orders._miners(seat,leader,1),0)
        self.assertEqual(orders._miners(seat,{9:leader[9].replace('traits=', 'available_traits=')},0),0)
        self.assertRaises(ValueError,orders._miners,seat,{9:leader[9].replace('id=7','id=1')},0)

    def test_references_not_neighbouring_entities(self):
        a='\t1=\n\t{\n\t\tship_class=shipclass_constructor\n\t\tships=\n\t\t{\n\t\t\t103 104 \n\t\t}\n\t}'
        b=a.replace('\t1=', '\t2=').replace('constructor','science_ship')
        rec=orders._records(a+'\n'+b,1)
        self.assertEqual(orders._fleet_counts(rec,[1]),{'constructor':2})
        self.assertRaises(ValueError,orders._fleet_counts,rec,[0])
        self.assertRaises(ValueError,orders._records,a+'\n'+a,1)

    def test_discount_only_applies_to_gatherers(self):
        self.assertEqual(orders._mineral_cost(100,'station_gatherers',1,-.25),75)
        self.assertEqual(orders._mineral_cost(100,'station_researchers',1,-.25),100)
        self.assertEqual(orders._mineral_cost(100,'station_gatherers',0,-.25),100)
        self.assertRaises(ValueError,orders._mineral_cost,100,'station_gatherers',1,-1.25)

    def test_queue_identity_and_country_filter(self):
        def indent(blob):
            lines=[]
            for source in blob.splitlines():
                depth,body=source.split(' ',1)
                lines.append('\t'*int(depth)+body)
            return '\n'.join(lines)
        order=indent("""4 paying_country=0
4 resources=
4 {
5 energy=300
4 }
4 buildable_clear_deposit_blocker=
4 {
5 deposit=40
5 planet=7
4 }""")
        deposit={40:'\t\ttype="d_failing_infrastructure"'}
        self.assertEqual(orders._queued(order,0,deposit,{}),
                         dict(kind='d_failing_infrastructure',resources={'energy':300.0}))
        self.assertIsNone(orders._queued(order,1,deposit,{}))
        with self.assertRaises(ValueError):
            orders._queued(order,0,{}, {})
        order=indent("""4 paying_country=0
4 resources=
4 {
5 alloys=100
4 }
4 buildable_ship=
4 {
5 ship_design_implementation=
5 {
6 design=1009
5 }
4 }""")
        ship={1009:'\t\t\t\tship_size="constructor"'}
        self.assertEqual(orders._queued(order,0,{},ship),
                         dict(kind='constructor',resources={'alloys':100.0}))
        with self.assertRaises(ValueError):
            orders._queued(order.replace('alloys=100','alloys=-1'),0,{},ship)


if __name__=='__main__':
    unittest.main()
