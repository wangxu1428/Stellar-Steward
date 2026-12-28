import sqlite3
import unittest
from contextlib import closing

from . import checkpoint23 as c


class Checkpoints(unittest.TestCase):
    def setUp(self):
        self.rows = [(c.FIRST+i, 10, bytes([i])*32) for i in range(35)]
        self.blocks = c.blocks(self.rows)
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        c.init(self.db, True)

    def test_interrupted_writes_and_stale_cursor(self):
        db = self.db
        for phase, count in [('data', 0), ('manifest', 0), ('committed', 1)]:
            def fault(at):
                if at == phase:
                    raise RuntimeError(phase)
            with self.assertRaisesRegex(RuntimeError, phase):
                c.append(db, self.blocks[0], 0, fault)
            self.assertEqual(c.resume(db, self.blocks), count)
        with self.assertRaises(ValueError):
            c.append(db, self.blocks[1], 0)
        with self.assertRaisesRegex(ValueError, 'Stale writer'):
            c.append(db, self.blocks[0], 0)
        for i in range(1, len(self.blocks)):
            c.append(db, self.blocks[i], i)
        self.assertEqual(c.resume(db, self.blocks), len(self.blocks))

    def test_no_shortcuts_for_verified_history(self):
        result = c.corruption_checks(self.rows)
        self.assertEqual(set(result), {'missing_first', 'missing_tail', 'digest', 'fields', 'manifest'})
        self.assertTrue(all(result.values()))

    def test_aggregate_only_misses_damage(self):
        with closing(sqlite3.connect(':memory:')) as db:
            c.init(db, False)
            c.record(db, self.rows)
            with db:
                db.execute("UPDATE results SET payload=x'00' WHERE idx=?", (c.FIRST,))
            self.assertEqual(c.aggregate(db), len(self.rows))
            with self.assertRaises(ValueError):
                c.scan(db, self.rows)

    def test_missing_or_invalid_input(self):
        for bad in (self.rows[1:], self.rows[::-1], [(c.FIRST, 5, b'')]):
            with self.assertRaises(ValueError):
                c.blocks(bad)
