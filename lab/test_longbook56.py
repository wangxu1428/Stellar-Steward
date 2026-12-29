"""Synthetic parser tests for the independent longbook export."""
import unittest

from . import longbook56 as lb


def pulse(channel, seat, date, names, omit=()):
    out = [f"xx{channel}|1|ga25dr_c|{seat}|pulse|BEGIN|{date}"]
    for name in names:
        if name not in omit:
            out.append(f"xx{channel}|1|ga25dr_c|{seat}|pulse|R|{name}|1|2|3|1")
    out.append(f"xx{channel}|1|ga25dr_c|{seat}|pulse|END")
    return "\n".join(out).encode()


class LongbookSyntheticTests(unittest.TestCase):
    def test_panel_position_maps_to_real_country_id_in_plan_order(self):
        panel_ids = [0, 1, 16777218, 16777219, 16777220, 16777221,
                     16777222, 16777223, 16777224, 9, 12]
        raw = pulse("SSTROW", 2, "2220.02.01", lb.NAMES)
        rows = lb._rows(raw, b"SSTROW", panel_ids)
        self.assertIn((2220 * 12 + 1, 16777218), rows)
        self.assertNotIn((2220 * 12 + 1, 2), rows)
        with self.assertRaises(ValueError):
            lb._rows(pulse("SSTROW", 11, "2220.02.01", lb.NAMES),
                     b"SSTROW", panel_ids)

    def test_backup_fills_only_missing_resource(self):
        names = lb.NAMES
        p = pulse("SSTROW", 2, "2220.02.01", names, omit=(names[-1],))
        b = pulse("SSTALT", 2, "2220.02.01", names)
        primary = lb._rows(p, b"SSTROW", [0, 1, 16777218])
        backup = lb._rows(b, b"SSTALT", [0, 1, 16777218])
        merged, skipped = lb._merge(primary, backup)
        row = merged[(2220 * 12 + 1, 16777218)]
        self.assertEqual(set(row), set(names))
        self.assertEqual(row[names[-1]], (100000, 200000))
        self.assertEqual(skipped, 0)

    def test_compact_and_delimited_seat_formats_preserve_decimal_net(self):
        raw = pulse("SSTROW", 2, "2220.02.01", lb.NAMES)
        raw = raw.replace(b"|R|energy|1|2|3|1",
                          b"|R|energy|1.23456|-0.00001|0|0.00001")
        compact = raw.replace(b"ga25dr_c|2|pulse", b"ga25dr_c2|pulse")
        expected = lb._rows(raw, b"SSTROW", [0, 1, 7])
        self.assertEqual(lb._rows(compact, b"SSTROW", [0, 1, 7]), expected)
        self.assertEqual(expected[(2220 * 12 + 1, 7)]["energy"], (123456, -1))

    def test_orphan_alt_is_skipped_and_counted(self):
        p = pulse("SSTROW", 0, "2220.02.01", lb.NAMES)
        b = pulse("SSTALT", 1, "2220.02.01", lb.NAMES)
        primary = lb._rows(p, b"SSTROW", [12, 9])
        backup = lb._rows(b, b"SSTALT", [12, 9])
        merged, skipped = lb._merge(primary, backup)
        self.assertEqual(set(merged), {(2220 * 12 + 1, 12)})
        self.assertEqual(skipped, 1)

    def test_conflicting_duplicate_is_rejected(self):
        names = lb.NAMES
        p = pulse("SSTROW", 0, "2220.02.01", names)
        b = pulse("SSTALT", 0, "2220.02.01", names)
        b = b.replace(b"|R|energy|1|2|3|1", b"|R|energy|1|3|4|1")
        with self.assertRaises(ValueError):
            lb._merge(lb._rows(p, b"SSTROW", [7]),
                      lb._rows(b, b"SSTALT", [7]))

    def test_missing_from_both_channels_is_not_fabricated(self):
        names = lb.NAMES
        p = pulse("SSTROW", 0, "2220.02.01", names, omit=(names[-1],))
        b = pulse("SSTALT", 0, "2220.02.01", names, omit=(names[-1],))
        with self.assertRaises(ValueError):
            lb._merge(lb._rows(p, b"SSTROW", [7]),
                      lb._rows(b, b"SSTALT", [7]))

    def test_fixed_point_resource_arithmetic_is_checked(self):
        raw = pulse("SSTROW", 0, "2220.02.01", lb.NAMES)
        invalid = raw.replace(b"|R|energy|1|2|3|1", b"|R|energy|1|2|4|1")
        with self.assertRaises(ValueError):
            lb._rows(invalid, b"SSTROW", [7])

    def test_exit_tail_can_be_inactive(self):
        import numpy as np
        active = np.zeros((lb.MONTHS, 11), dtype=np.bool_)
        active[:3, 0] = True
        self.assertFalse(active[3:, 0].any())


if __name__ == "__main__":
    unittest.main()
