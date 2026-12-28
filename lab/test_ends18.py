"""Synthetic saved-country checks, no local game or lab files required."""
import unittest
from . import ends18 as ends


def block(depth,key,body):
    prefix='\t'*depth
    return f'{prefix}{key}=\n{prefix}{{\n{body}{prefix}}}\n'


def ids(key,values):
    return block(2,key,'\t\t\t'+values+'\n')


class SaveOutcomeTests(unittest.TestCase):
    def test_tech_levels_do_not_count_queued_choices(self):
        status=('\t\t\ttechnology="tech_a"\n\t\t\tlevel=1\n'
                '\t\t\ttechnology="tech_b"\n\t\t\tlevel=4\n'
                '\t\t\t\ttechnology="tech_offer"\n')
        self.assertEqual(ends._research(status),dict(tech_count=2,tech_levels=5))
        self.assertRaises(ValueError,ends._research,status.replace('tech_b','tech_a'))
        self.assertRaises(ValueError,ends._research,status.replace('level=4','level=-1'))

    def test_current_budget_not_last_month(self):
        def phase(name,expense):
            chunks=[]
            for key,values in (('income',[2,5]),('expenses',[expense]),('balance',[-1,5])):
                body=''.join(block(5,'category_'+str(i),'\t'*6+'energy='+str(v)+'\n')
                             for i,v in enumerate(values))
                chunks.append(block(4,key,body))
            return block(3,name,''.join(chunks))
        stock=block(2,'modules',block(3,'standard_economy_module',
                    block(4,'resources','\t'*5+'energy=91.42\n')))
        def run(expense):
            return ends._economy(stock+block(2,'budget',phase('current_month',expense)+phase('last_month',2)))
        r=run(3)
        self.assertEqual(r['income'],{'energy':7})
        self.assertEqual(r['net'],{'energy':4})
        self.assertEqual(r['stock'],{'energy':91.42})
        self.assertEqual(r['budget_residuals'],{})
        self.assertEqual(run(2)['budget_residuals'],{'energy':1})
        self.assertRaises(ValueError,run,'NaN')

    def test_real_assignments_not_capacity(self):
        colony=('\t\tnum_pops=17\n'+ids('pop_jobs','3')+
                ids('districts','6')+ids('buildings_cache','8'))
        job=('\t\ttype="civilian"\n\t\tplanet=1\n\t\tworkforce=100\n'+
             block(2,'pop_groups','\t'*4+'pop_group=2\n'+'\t'*4+'amount=14\n'))
        index=dict(colony={1:colony},pop_jobs={3:job},
                   districts={6:'\t\ttype="district_test"\n\t\tlevel=3\n'},
                   buildings={8:'\t\ttype="building_test"\n'})
        r=ends._settlements(ids('owned_planets','1'),index)
        self.assertEqual(r['num_pops'],17)
        self.assertEqual(r['jobs'],{'civilian':14})
        self.assertEqual(r['assignment_gap'],3)
        self.assertEqual(r['districts'],{'district_test':3})
        self.assertEqual(r['buildings'],{'building_test':1})
        self.assertRaises(ValueError,ends._settlements,ids('owned_planets','1 1'),index)
        index['pop_jobs'][3]=job.replace('planet=1','planet=9')
        self.assertRaises(ValueError,ends._settlements,ids('owned_planets','1'),index)


if __name__=='__main__':
    unittest.main()
