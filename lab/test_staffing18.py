import unittest
from lab import staffing18 as s


def block(name,body,depth=2):
    t='\t'*depth
    return t+name+'=\n'+t+'{\n'+body+t+'}\n'


def job(kind='farmer',maximum=100,limit=80,workforce=55,automatic=10,assigned=45):
    text=('\t\ttype="'+kind+'"\n\t\tplanet=44\n'+
          f'\t\tmax_workforce={maximum}\n\t\tworkforce_limit={limit}\n'+
          f'\t\tworkforce={workforce}\n\t\tautomated_workforce={automatic}\n'+
          '\t\tautomated_workforce_limit=99\n\t\tbonus_workforce=40.5\n')
    return text+block('pop_groups',f'\t\t\t{{\n\t\t\t\tpop_group=7\n\t\t\t\tamount={assigned}\n\t\t\t}}\n')


class Staffing(unittest.TestCase):
    def test_no_double_count(self):
        j=s._job(job(),44)
        self.assertEqual(j['vacancy_upper'],25)
        self.assertEqual(j['restricted_capacity'],20)
        self.assertEqual(j['automated'],10)
        self.assertEqual(j['assigned'],45)
        self.assertEqual(s._job(job(workforce=45),44)['vacancy_upper'],25)
        self.assertEqual(s._job(job(workforce=70),44)['vacancy_upper'],10)
        self.assertEqual(s._job(job(limit=0),44)['vacancy_upper'],0)
        self.assertEqual(s._job(job(limit=130),44)['vacancy_upper'],45)

    def test_unbounded_and_sentinel(self):
        j=s._job(job('civilian',-1,-1,44,-1),44)
        self.assertEqual(j['vacancy_upper'],0)
        self.assertEqual(j['assigned'],45)
        self.assertFalse(j['bounded'])
        self.assertEqual(s._job(job('maintenance_drone',-1,-1,99,-1),44)['vacancy_upper'],0)
        self.assertRaises(ValueError,s._job,job(),7)
        self.assertRaises(ValueError,s._job,job().replace('amount=45','amount=-1'),44)
        self.assertRaises(ValueError,s._job,job().replace('workforce_limit=80','workforce_limit=bad'),44)

    def test_homeworld_may_belong_to_somebody_else(self):
        country='\t\tfounder_species_ref=13\n'
        species={13:block('home_planet','\t\t\ttype=planet\n\t\t\treference=71\n')}
        self.assertEqual(s._founder_home(country,species),71)
        self.assertIsNone(s._founder_home('',species))

    def test_missing_housing_is_unknown_and_deficits_never_cancel(self):
        self.assertIsNone(s._housing('')['free_housing'])
        rows=[s._housing(f'\t\ttotal_housing=100\n\t\thousing_usage={used}\n\t\tfree_housing={100-used}\n')
              for used in (70,109.75)]
        summary=s._summary(rows)
        self.assertEqual(summary['housing_shortage'],9.75)
        self.assertEqual(summary['housing_surplus'],30)
        self.assertEqual(summary['overcrowded_worlds'],1)
