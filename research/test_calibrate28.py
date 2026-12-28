import unittest
from . import calibrate28 as c


class TestEvidence(unittest.TestCase):
    def test_repeated_menu_is_not_a_draw(self):
        rows=[dict(investment=dict(cards=l)) for l in
              [[c.CARDS[0]], [c.CARDS[0]], [], [], [c.CARDS[1],c.CARDS[0]], list(c.CARDS[:2])]]
        self.assertEqual(c.transitions(rows),[(2,0),(4,3)])

    def test_bad_offer(self):
        for l in [['unknown'],[c.CARDS[1]]*2]:
            with self.assertRaises(ValueError):
                c.mask(l)

    def test_war_is_one_span_and_net_is_removed(self):
        history=[dict(date=str(i),rows={'0':dict(investment=dict(cards=list(c.CARDS[:i%2])),
            stock=dict(alloys=1000-i),net=dict(alloys=2,engineering_research=0,
            society_research=2,physics_research=1))}) for i in range(241)]
        lines=['SSTWAR19|country|%d|industry|%s'%(i,'war' if 25<=i<60 else 'opening')
               for i in range(240)]
        def run(items):
            return c.extract(history,{'country':{'country_id':0}},'\n'.join(items))
        data=run(lines)
        self.assertEqual((data['war_span'],data['gross_use']),([35],3))
        with self.assertRaises(ValueError):
            run(lines+lines[:1])
