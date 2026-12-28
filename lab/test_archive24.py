import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from . import archive24 as a, fleets24, program


def save_blob(date, meta=None):
    stream = BytesIO()
    with ZipFile(stream,'w') as z:
        for name, value in [('meta',meta or date),('gamestate',date)]:
            z.writestr(name,'version="Corona Borealis v4.6.2"\ndate="'+value+'"\n')
    return stream.getvalue()


class CaptureTests(unittest.TestCase):
    def test_full_twenty_year_window(self):
        monitor=a.Capture(Path('unused'),240)
        self.assertEqual(len(monitor.expected),240)
        self.assertIn('autosave_2220.01.01.sav',monitor.expected)
        with self.assertRaises(ValueError):
            a.filename(241)
        with self.assertRaises(ValueError):
            a.Capture(Path('unused'),239)

    def test_twelve_months_per_year(self):
        self.assertEqual(a.filename(1),'autosave_2200.02.01.sav')
        self.assertEqual(a.filename(120),'autosave_2210.01.01.sav')
        with self.assertRaises(ValueError):
            a.filename(0)
        with self.assertRaises(ValueError):
            a.validate(save_blob('2200.02.01','2200.01.01'),a.filename(1))
        plan = dict(start=0, stop=3600, params={'random':'saved'})
        self.assertIn('-igc=fast_forward 3601',program.arguments(plan))
        self.assertIn('-igc=game_paused false',program.arguments(dict(plan,monthly_capture=1)))

    def test_rotation_damage_and_holes(self):
        with TemporaryDirectory() as root:
            p = Path(root).resolve()
            d = p/'save games/lab'
            d.mkdir(parents=True)
            seed = d/'seed.sav'
            seed.write_bytes(save_blob('2200.01.01'))
            monitor = a.Capture(p)
            (d/a.filename(1)).write_bytes(b'partial')
            monitor.poll()
            self.assertFalse(monitor.copied)
            with self.assertRaises(ValueError):
                monitor.finish()
            for i in range(1,121):
                f = d/a.filename(i)
                f.write_bytes(save_blob(program.date(i*30)))
                monitor.poll()
                f.unlink()
            monitor.finish()
            for k,v in fleets24.hooks().items():
                program._write(p/'mod/stellar_steward_observer'/k,v)
            program._write(p/'logs/error.log','')
            plan = dict(monthly_capture=1, template='campaign', start=0, stop=3600,
                        params={'baseline':a.runner.digest(seed)})
            self.assertEqual(len(list(a.files(p,plan))),121)
            (p/'monthly'/a.filename(52)).write_bytes(b'mutated')
            with self.assertRaisesRegex(ValueError,'changed'):
                list(a.files(p,plan))
