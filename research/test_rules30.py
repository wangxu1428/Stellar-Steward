import unittest
from .rules30 import Empire,typical,blocks,modifiers,allows


class Gate(unittest.TestCase):
    def test_conditional(self):
        body=blocks("""modifier = { x = 2 }
        triggered_modifier = { potential = { owner = { country_uses_food = yes } }
           modifier = { x = @gain } }
        triggered_modifier = { potential = { owner = { is_gestalt = yes } }
           y = 1 }""")
        self.assertEqual(modifiers(body,typical(),{'@gain':'3'}),{'x':5})
        self.assertEqual(modifiers(body,Empire(frozenset({'is_gestalt'})),{}),{'x':2,'y':1})

    def test_conditions(self):
        with self.assertRaises(ValueError):
            allows(blocks('unsupported = yes'),typical())
        self.assertTrue(allows(blocks('OR = { country_uses_food = yes is_nomadic = yes }'),typical()))
        self.assertFalse(allows(blocks('NOT = { has_origin = origin_default }'),typical()))
