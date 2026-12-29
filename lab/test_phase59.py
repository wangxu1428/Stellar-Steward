import unittest

from lab.phase59 import classify


class ClassifyTests(unittest.TestCase):
    def make(self, **changes):
        value = {"primary": 90, "mirror": 90, "snapshot": 100,
                 "following": 105, "net": 5, "step": 1}
        value.update(changes)
        return value

    def test_bridged_example(self):
        self.assertEqual(classify(self.make()), {"delta": 10, "state": "bridged"})

    def test_unresolved_legal_variant(self):
        self.assertEqual(classify(self.make(following=0)), {"delta": 10, "state": "unresolved"})

    def test_priority_conflict(self):
        self.assertEqual(classify(self.make(primary=91, mirror=90, snapshot=91)),
                         {"delta": 0, "state": "conflict"})

    def test_aligned_precedes_bridge(self):
        self.assertEqual(classify(self.make(primary=100, mirror=100)),
                         {"delta": 0, "state": "aligned"})

    def test_signed_delta_and_net(self):
        self.assertEqual(classify(self.make(snapshot=80, net=-20, following=60)),
                         {"delta": -10, "state": "bridged"})

    def test_input_is_unchanged(self):
        value = self.make()
        before = value.copy()
        classify(value)
        self.assertEqual(value, before)

    def test_rejects_missing_or_extra_keys(self):
        value = self.make()
        del value["following"]
        with self.assertRaises(ValueError):
            classify(value)
        with self.assertRaises(ValueError):
            classify(self.make(extra=0))

    def test_rejects_non_dict(self):
        for value in (None, [], (), self.make().items()):
            with self.subTest(value=value), self.assertRaises(ValueError):
                classify(value)

    def test_rejects_bool_and_other_non_exact_ints(self):
        for key, value in (("primary", True), ("net", False),
                           ("step", 1.0), ("snapshot", "100")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                classify(self.make(**{key: value}))

    def test_rejects_negative_non_signed_fields_and_bad_step(self):
        for key in ("primary", "mirror", "snapshot", "following"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                classify(self.make(**{key: -1}))
        for step in (0, -1, 2):
            with self.subTest(step=step), self.assertRaises(ValueError):
                classify(self.make(step=step))


if __name__ == "__main__":
    unittest.main()
