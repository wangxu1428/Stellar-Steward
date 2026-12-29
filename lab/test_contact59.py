import unittest

from lab.contact59 import estimate


class EstimateTests(unittest.TestCase):
    def valid(self, **overrides):
        value = {"gross": 411111, "same_day": True, "ordinary": True, "day_zero": False, "completed": False, "xenophile": False}
        value.update(overrides)
        return value

    def test_estimate_and_input_unchanged(self):
        value = self.valid()
        before = value.copy()
        self.assertEqual(estimate(value), 4111110)
        self.assertEqual(value, before)

    def test_bounds_and_xenophile_multiplier(self):
        self.assertEqual(estimate(self.valid(gross=0)), 4000000)
        self.assertEqual(estimate(self.valid(gross=999999, xenophile=True)), 10000000)
        self.assertEqual(estimate(self.valid(gross=2000000)), 10000000)
        self.assertEqual(estimate(self.valid(gross=0, xenophile=True)), 4000000)

    def test_nonmatching_conditions(self):
        for key in ("same_day", "ordinary"):
            self.assertIsNone(estimate(self.valid(**{key: False})))
        for key in ("day_zero", "completed"):
            self.assertIsNone(estimate(self.valid(**{key: True})))

    def test_invalid_shape_and_types(self):
        value = self.valid()
        del value["completed"]
        with self.assertRaises(ValueError): estimate(value)
        for value in ([], self.valid(extra=False), self.valid(gross=True), self.valid(gross=-1), self.valid(gross=1.0), self.valid(xenophile=1), self.valid(same_day=0)):
            with self.subTest(value=value), self.assertRaises(ValueError): estimate(value)


if __name__ == "__main__":
    unittest.main()
