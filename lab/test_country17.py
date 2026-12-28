"""Synthetic identity checks. No save, player data or game process needed."""
import unittest

from lab.country17 import _parse, identity_trigger


def _empire(key,ethics=('ethic_example',),capital=2,kind='default'):
    traits=' '.join('"'+e+'"' for e in ethics)
    return f'''	{key}=
	{{
		capital={capital}
		ethos=
		{{
			ethics=
			{{
				{traits}
			}}
		}}
		government=
		{{
			authority="auth_example"
			civics=
			{{
				"civic_example"
			}}
			origin="origin_example"
		}}
		owned_planets=
		{{
			2
		}}
		type="{kind}"
	}}'''


def _galaxy(*entries):
    return ('player=\n{\n\t{\n\t\tcountry=0\n\t}\n}\ncountry=\n{\n'
            +'\n'.join(entries)+'\n}\n')


class CountryTests(unittest.TestCase):
    def test_full_id_and_special_country_exclusion(self):
        rows=_parse(_galaxy(_empire(0),_empire(16777218,('ethic_machine',)),
                            _empire(9,kind='fallen_empire'),_empire(10,capital=4294967295)))
        self.assertEqual([r['country_id'] for r in rows],[0,16777218])
        self.assertEqual([r['player'] for r in rows],[True,False])
        check=identity_trigger(rows[1])
        for condition in ('is_country_type = default','num_owned_planets = 1',
                          'has_origin = origin_example','has_ethic = ethic_machine',
                          'has_authority = auth_example','has_civic = civic_example'):
            self.assertIn(condition,check)
        self.assertNotIn('is_ai',check)

    def test_ambiguous_subset_and_duplicate(self):
        left,right=_parse(_galaxy(_empire(0),_empire(1,('ethic_example','ethic_extra'))))
        self.assertFalse(left['unique'])
        self.assertTrue(right['unique'])
        self.assertRaises(ValueError,identity_trigger,left)
        for record in _parse(_galaxy(_empire(0),_empire(1))):
            self.assertRaises(ValueError,identity_trigger,record)

    def test_invalid_references_and_unsafe_tokens(self):
        for blob in (_galaxy(_empire(0,capital=56)),_galaxy(_empire(1)),
                     _galaxy(_empire(0),_empire(0)),_galaxy(_empire(0,('ethic_bad}',)))):
            self.assertRaises(ValueError,_parse,blob)
        row=_parse(_galaxy(_empire(0)))[0]
        for changes in ({'colonies':True},{'origin':'origin_example }'},
                        {'authority':'auth_test\n'},{'civics':['civic_a # bad']}):
            self.assertRaises(ValueError,identity_trigger,row|changes)


if __name__=='__main__':
    unittest.main()
