import unittest
from .rules30 import Empire,allows,blocks,compile_rules


class Guard(unittest.TestCase):
    def setUp(self):
        self.empire=Empire(frozenset({'country_uses_food'}),frozenset({'a','b'}),frozenset({'bio','rock'}))

    def test_exists_binds_a_single_witness(self):
        for entity,test,a,b in [('planet','is_planet_class','a','b'),('species','is_archetype','bio','rock')]:
            prefix='any_owned_'+entity+' = { '
            self.assertFalse(allows(blocks(prefix+test+' = '+a+' '+test+' = '+b+' }'),self.empire))
            self.assertTrue(allows(blocks(prefix+test+' = '+a+' } '+prefix+test+' = '+b+' }'),self.empire))
            self.assertFalse(allows(blocks(prefix+'NOT = { '+test+' = '+a+' } }'),Empire(frozenset())))
            self.assertTrue(allows(blocks(prefix+test+' = '+a+' NOT = { '+test+' = '+b+' } }'),self.empire))

    def test_negation(self):
        for op,truth in [('AND','0001'),('OR','0111'),('NOT','1000'),('NOR','1000'),('NAND','1110')]:
            for i in range(4):
                a,b=['yes' if i&n else 'no' for n in (2,1)]
                text=op+' = { country_uses_food = '+a+' country_uses_food = '+b+' }'
                self.assertEqual(allows(blocks(text),self.empire),truth[i]=='1',(op,i))

    def test_unresolved_is_not_a_negative(self):
        for text in ('any_owned_planet = { future_cond = yes }',
                     'any_owned_planet = { is_archetype = bio }',
                     'NOT = { is_planet_class = a }',
                     'OR = { country_uses_food = yes missing = no }',
                     'owner = yes'):
            with self.subTest(text=text),self.assertRaises(ValueError):
                allows(blocks(text),self.empire)

    def test_return_to_country(self):
        self.assertTrue(allows(blocks('''owner = { any_owned_planet = {
            owner = { country_uses_food = yes }
            is_planet_class = a } country_uses_food = yes }'''),self.empire))
