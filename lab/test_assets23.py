"""Run python -B -m unittest lab.test_assets23. No installed game required."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab.assets23 import CatalogCache, _fixture
from research.tech_race14 import Catalog, TARGETS


class Assets(unittest.TestCase):
    def setUp(self):
        tmp = Path('work/tmp').resolve()
        tmp.mkdir(parents=True, exist_ok=True)
        owned = TemporaryDirectory(dir=tmp, prefix='assets23-test-')
        self.addCleanup(owned.cleanup)
        self.game = Path(owned.name)
        self.version = self.game / 'launcher-settings.json'
        self.version.write_text('{"version":"A"}', encoding='utf-8')
        _fixture(self.game, 3)
        self.common = self.game / 'common'
        tier = self.common / 'technology/tier/00_tier.txt'
        tier.parent.mkdir(parents=True)
        tier.write_text('0 = { previously_unlocked = 0 }\n', encoding='utf-8')
        self.variable = self.common / 'scripted_variables/cost.txt'
        self.variable.parent.mkdir()
        self.variable.write_text('@value = 10\n', encoding='utf-8')
        self.tech = self.common / 'technology/10_tech.txt'
        self.tech.write_text(''.join(
            f'{key} = {{\narea = physics\ntier = 0\ncost = @value\n}}\n'
            for key in TARGETS), encoding='utf-8-sig')
        self.cache = CatalogCache()

    def read(self, **kw):
        return self.cache.read(self.game, **kw)

    def test_byte_changes_and_reader_isolation(self):
        first = self.read()
        self.assertEqual(vars(first), vars(Catalog(self.game)))
        first.threshold.clear()
        first.rows.clear()
        first.options = 0
        self.assertEqual(vars(self.read()), vars(Catalog(self.game)))
        before = self.variable.stat()
        self.variable.write_text('@value = 20\n', encoding='utf-8')
        os.utime(self.variable, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(self.variable.stat().st_size, before.st_size)
        updated = self.read()
        self.assertEqual(vars(updated), vars(Catalog(self.game)))
        self.assertEqual(updated.rows[TARGETS[0]].cost, 20)
        self.assertEqual((self.cache.hits, self.cache.builds), (1, 2))

    def test_version_dlc_and_mod_order(self):
        self.read()
        self.version.write_text('{"version":"B"}', encoding='utf-8')
        self.read()
        a, b = ('a', self.game / 'a'), ('b', self.game / 'b')
        _fixture(a[1], 7)
        _fixture(b[1], 8)
        self.assertEqual(self.read(dlc=[a]).options, 7)
        self.assertEqual(self.read(mods=[a]).options, 7)
        self.assertEqual(self.read(dlc=[a], mods=[b]).options, 8)
        self.assertEqual(self.read(mods=[a, b]).options, 8)
        self.assertEqual(self.read(mods=[b, a]).options, 7)
        self.assertEqual(self.read(mods=[b, a]).options, 7)
        self.assertEqual((self.cache.hits, self.cache.builds), (1, 7))
        with self.assertRaises(FileNotFoundError):
            self.read(mods=[('missing', self.game / 'absent')])

    def test_added_deleted_and_invalid_files(self):
        self.read()
        extra = self.tech.with_name('extra.txt')
        extra.write_text('extra = {\narea = physics\ntier = 0\n}\n', encoding='utf-8')
        self.assertIn('extra', self.read().rows)
        extra.write_text('broken = {', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'unclosed'):
            self.read()
        extra.unlink()
        self.assertEqual(vars(self.read()), vars(Catalog(self.game)))
        original = self.tech.read_bytes()
        self.tech.unlink()
        with self.assertRaisesRegex(ValueError, 'missing vanilla'):
            self.read()
        self.tech.write_bytes(original)
        self.assertEqual(vars(self.read()), vars(Catalog(self.game)))
        self.assertEqual((self.cache.hits, self.cache.builds), (1, 3))
