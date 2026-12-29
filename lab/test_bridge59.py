import unittest

from lab.bridge59 import diagnose


class DiagnoseTests(unittest.TestCase):
    def setUp(self):
        self.phase = {
            "primary": 10,
            "mirror": 10,
            "snapshot": 6000010,
            "following": 6000013,
            "net": 3,
            "step": 1,
        }
        self.contact = {
            "gross": 600000,
            "same_day": True,
            "ordinary": True,
            "day_zero": False,
            "completed": False,
            "xenophile": False,
        }

    def test_one_sided_contact_is_not_a_symmetric_credit(self):
        # Synthetic stocks preserve the same-day gap and later net change.
        start = 12000000
        for gross, net, gap in [(600000, 475000, 6000000), (525000, 525000, 0)]:
            row = dict(self.phase, primary=start, mirror=start,
                       snapshot=start + gap, following=start + gap + net, net=net)
            event = dict(self.contact, gross=gross)
            result = diagnose(row, event, 100000000)
            self.assertEqual(result["delta"], gap)
            self.assertEqual(result["candidate"], 10 * gross)
            self.assertIs(result["match"], gap > 0)
            for key in ("completed", "day_zero", "xenophile"):
                self.assertFalse(diagnose(row, dict(event, **{key: True}), 100000000)["match"])
            self.assertFalse(diagnose(dict(row, mirror=start+1), event, 100000000)["match"])
            self.assertFalse(diagnose(dict(row, following=start+gap+net+1),
                                      event, 100000000)["match"])

    def test_synthetic_bridge_matches_unique_delta(self):
        phase_before = self.phase.copy()
        contact_before = self.contact.copy()
        result = diagnose(self.phase, self.contact, 9000000)
        self.assertEqual(result, {
            "state": "bridged",
            "delta": 6000000,
            "low": 6000000,
            "high": 6000000,
            "candidate": 6000000,
            "match": True,
        })
        self.assertEqual(self.phase, phase_before)
        self.assertEqual(self.contact, contact_before)

    def test_negative_net_and_negative_delta_are_valid(self):
        phase = {
            "primary": 10,
            "mirror": 10,
            "snapshot": 5,
            "following": 2,
            "net": -3,
            "step": 1,
        }
        result = diagnose(phase, {
            "gross": 0, "same_day": False, "ordinary": False,
            "day_zero": False, "completed": False, "xenophile": False,
        }, 20)
        self.assertEqual(result["state"], "bridged")
        self.assertEqual(result["delta"], -5)
        self.assertEqual((result["low"], result["high"]), (-5, -5))
        self.assertIsNone(result["candidate"])
        self.assertFalse(result["match"])

    def test_cap_clamp_does_not_confirm_match(self):
        phase = {
            "primary": 10, "mirror": 10, "snapshot": 20,
            "following": 20, "net": 3, "step": 1,
        }
        contact = {
            "gross": 1000000, "same_day": True, "ordinary": True,
            "day_zero": False, "completed": False, "xenophile": False,
        }
        result = diagnose(phase, contact, 20)
        self.assertEqual(result["state"], "unresolved")
        self.assertEqual((result["low"], result["high"]), (10, None))
        self.assertEqual(result["candidate"], 10000000)
        self.assertFalse(result["match"])

    def test_mirror_and_following_are_cap_checked(self):
        phase = dict(self.phase, mirror=9000001)
        with self.assertRaises(ValueError):
            diagnose(phase, self.contact, 9000000)
        phase = dict(self.phase, following=9000001)
        with self.assertRaises(ValueError):
            diagnose(phase, self.contact, 9000000)

    def test_dependency_validation_rejects_invalid_shapes_and_types(self):
        with self.assertRaises(ValueError):
            diagnose([], self.contact, 9000000)
        with self.assertRaises(ValueError):
            diagnose(self.phase, dict(self.contact, gross=True), 9000000)
        with self.assertRaises(ValueError):
            diagnose(self.phase, self.contact, True)
        with self.assertRaises(ValueError):
            diagnose(dict(self.phase, net=False), self.contact, 9000000)

    def test_conflict_and_unresolved_never_match(self):
        conflict = dict(self.phase, mirror=11)
        self.assertEqual(diagnose(conflict, self.contact, 9000000)["state"], "conflict")
        unresolved = dict(self.phase, following=6000014)
        result = diagnose(unresolved, self.contact, 9000000)
        self.assertEqual(result["state"], "unresolved")
        self.assertFalse(result["match"])


if __name__ == "__main__":
    unittest.main()
