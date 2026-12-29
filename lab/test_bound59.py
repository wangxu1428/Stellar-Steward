import json
import unittest

from lab.bound59 import interval


class IntervalTests(unittest.TestCase):
    def test_clamp_boundaries_and_interior(self):
        self.assertEqual(interval({"cap": 9, "closing": 0, "net": -1, "opening": 2}),
                         {"high": -1, "low": None})
        self.assertEqual(interval({"cap": 9, "closing": 0, "net": 0, "opening": 2}),
                         {"high": -2, "low": None})
        self.assertEqual(interval({"cap": 9, "closing": 9, "net": 1, "opening": 2}),
                         {"low": 6, "high": None})
        self.assertEqual(interval({"cap": 9, "closing": 4, "net": 1, "opening": 2}),
                         {"low": 1, "high": 1})

    def test_input_unchanged_and_json_result(self):
        value = {"cap": 9, "closing": 4, "net": 1, "opening": 2}
        original = value.copy()
        result = interval(value)
        self.assertEqual(value, original)
        json.dumps(result)

    def test_invalid_values_raise_value_error(self):
        valid = {"cap": 9, "closing": 0, "net": -1, "opening": 2}
        cases = [
            None, list(valid.items()), {"closing": 0, "net": -1, "opening": 2},
            {**valid, "extra": 0}, {**valid, "cap": True},
            {**valid, "closing": 0.0}, {**valid, "opening": "2"},
            {**valid, "net": False}, {**valid, "cap": 0},
            {**valid, "opening": 10}, {**valid, "closing": -1},
        ]
        for case in cases:
            with self.subTest(case=case):
                with self.assertRaises(ValueError):
                    interval(case)


if __name__ == "__main__":
    unittest.main()
