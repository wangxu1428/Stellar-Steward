import unittest

from research.researchmap65 import closure


class ClosureTests(unittest.TestCase):
    def test_order_dedup_owned(self):
        req = {
            "goal": ["a", "b", "owned"],
            "a": ["base"],
            "b": ["base"],
            "base": [],
            "owned": ["outside"],
        }
        self.assertEqual(closure("goal", req, {"owned"}), ["base", "a", "b", "goal"])

    def test_owned_target(self):
        self.assertEqual(closure("goal", {}, {"goal"}), [])

    def test_missing(self):
        with self.assertRaises(ValueError):
            closure("x", {}, set())
        with self.assertRaises(ValueError):
            closure("g", {"g": ["x"]}, set())

    def test_cycle(self):
        with self.assertRaises(ValueError):
            closure("a", {"a": ["b"], "b": ["a"]}, set())

    def test_deep(self):
        n = 2500
        req = {str(i): [str(i - 1)] for i in range(1, n)}
        req["0"] = []
        result = closure(str(n - 1), req, set())
        self.assertEqual(len(result), n)
        self.assertEqual((result[0], result[-1]), ("0", str(n - 1)))


if __name__ == "__main__":
    unittest.main()
