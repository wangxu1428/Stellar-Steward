import unittest

from research.topology65 import ordered


class OrderedTests(unittest.TestCase):
    def test_priority_and_input_order_ties(self):
        self.assertEqual(
            ordered(["a", "b", "c"], {}, {"a": 1, "b": 3}), ["b", "a", "c"]
        )

    def test_dependencies_gate_priority(self):
        self.assertEqual(
            ordered(["a", "b", "c"], {"c": ["a"]}, {"b": 10, "c": 20}), ["b", "a", "c"]
        )

    def test_empty_and_default_scores(self):
        self.assertEqual(ordered([], {}, {}), [])
        self.assertEqual(ordered(["x", "y"], {}, {}), ["x", "y"])

    def test_invalid_nodes_and_references(self):
        cases = [
            (["a", "a"], {}, {}),
            ([""], {}, {}),
            (["a", 1], {}, {}),
            (["a"], {"missing": []}, {}),
            (["a"], {"a": ["missing"]}, {}),
            (["a"], {}, {"missing": 1}),
        ]
        for args in cases:
            with self.subTest(args=args), self.assertRaises(ValueError):
                ordered(*args)

    def test_invalid_scores_dependencies_and_cycles(self):
        cases = [
            (["a"], {}, {"a": True}),
            (["a"], {"a": "b"}, {}),
            (["a"], {"a": ["a"]}, {}),
            (["a", "b"], {"a": ["b"], "b": ["a"]}, {}),
        ]
        for args in cases:
            with self.subTest(args=args), self.assertRaises(ValueError):
                ordered(*args)


if __name__ == "__main__":
    unittest.main()
