import unittest
from .tempo49 import compare, _block, _parse


class EquivalenceTests(unittest.TestCase):
    def test_inlining_and_short_circuit(self):
        helpers = {"check_pair": _parse("{ OR = { a = yes b = yes } }")}
        a = "owner_main_species = { check_pair = yes } c = yes"
        b = "c = yes owner_main_species = { OR = { b = yes a = yes } }"
        self.assertEqual(compare(a, b, helpers), 16)
        self.assertRaises(ValueError, compare, a, b.replace("OR", "AND"), helpers)
        self.assertRaises(ValueError, compare, a, b.replace("owner_main_species", "root"), helpers)
        self.assertRaises(ValueError, compare, a, b.replace("b = yes", "b = no"), helpers)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            _block("a = { x = yes }\na = { x = yes }", "a")
        for text in ("{", "{}", "{ a = yes } extra", "{ a = no { x = y }", "{ a = -1 }"):
            self.assertRaises(ValueError, _parse, text)
        self.assertRaises(ValueError, compare, "f = yes", "x = no",
                          {"f": _parse("{ f = yes }")})

    def test_original_guard(self):
        expr = "from? = { good = yes }"
        self.assertEqual(compare(expr, expr, {}), 2)
        self.assertRaises(ValueError, compare, expr, "root = { good = yes }", {})
