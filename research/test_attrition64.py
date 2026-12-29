import unittest

from research.attrition64 import bounds


class BoundsTests(unittest.TestCase):
    def test_basic_loss_and_no_loss(self):
        self.assertEqual(
            bounds({"frigate": 8, "scout": 3}, {"frigate": 5, "scout": 4}),
            {"frigate": 3, "scout": 0},
        )

    def test_reinforcements_mask_losses(self):
        self.assertEqual(
            bounds({"frigate": 8}, {"frigate": 9}, {"frigate": 4}), {"frigate": 3}
        )

    def test_union_includes_missing_types(self):
        self.assertEqual(bounds({"a": 2}, {"b": 5}, {"c": 7}), {"a": 2, "b": 0, "c": 7})

    def test_omitted_built_is_zero(self):
        self.assertEqual(bounds({"x": 2}, {"x": 2}), {"x": 0})

    def test_rejects_invalid_counts_and_keys(self):
        cases = [
            ({"x": True}, {}, None, TypeError),
            ({"x": 1.0}, {}, None, TypeError),
            ({"x": -1}, {}, None, ValueError),
            ({"": 1}, {}, None, ValueError),
            ({}, {"": 1}, None, ValueError),
            ({}, {}, {"x": False}, TypeError),
        ]
        for before, after, built, error in cases:
            with (
                self.subTest(before=before, after=after, built=built),
                self.assertRaises(error),
            ):
                bounds(before, after, built)


if __name__ == "__main__":
    unittest.main()
