import json
from pathlib import Path
import tempfile
import unittest

from lab import window36 as w


class WindowsTest(unittest.TestCase):
    def test_intervention_is_capacity_only(self):
        code = w.compile_events()
        content = "\n".join(code.values())
        self.assertIn("job_foundry_add = 100",content)
        self.assertIn("job_physicist_add = 100",content)
        self.assertNotIn("add_resource",content)
        self.assertNotIn("add_research",content)
        self.assertIn("is_multiplayer = no",content)

    def test_parser(self):
        root = Path("work/tmp")
        root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as d:
            p = Path(d)
            (p/"logs").mkdir()
            (p/"window36.json").write_text(json.dumps(dict(seed="s",order="control",months=1,gap=1)))
            (p/"probe29.json").write_text(json.dumps(dict(source="s",branch="control",build="x")))
            body = ("SS36|2200.01.07|net|1|2|3|4|5|6\nSS36|2200.01.07|staff|1|2|3\n"
                    f"SSTOBS|1|{p.name}|pulse|BEGIN|2200.02.01\n"
                    f"SSTOBS|1|{p.name}|pulse|R|alloys|123|4|5|1\n")
            f = p/"logs/game.log"
            f.write_text(body)
            self.assertEqual(w.read_run(p)["stock"][0],[123])
            for bad in (body+body,body.replace("02.01","03.01"),body.replace("123","NaN"),""):
                f.write_text(bad)
                with self.assertRaises(ValueError):
                    w.read_run(p)
