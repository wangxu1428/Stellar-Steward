import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from .challenge60 import challenge
from .distill60 import distill, read_training
from .traces60 import export
from .train60 import demo, run


class TraceTests(unittest.TestCase):
    def test_complete_export_and_split_guard(self):
        data = demo()
        with TemporaryDirectory() as td:
            path = Path(td)
            model = path / "policy"
            seal, _ = run(data, model, months=13, copies=1, rounds=1, epochs=2)
            for test, name, seats in (
                (False, "train", seal["train_seats"]),
                (True, "evaluation", 4),
            ):
                sub = path / name
                meta = export(data, model, sub, test=test)
                rows = [json.loads(s) for s in (sub / (name + ".jsonl")).read_text().splitlines()]
                self.assertEqual(len(rows), meta["decisions"])
                self.assertEqual(len(rows), seats * 3 * 2)
                self.assertEqual(sum(row["label"]["terminal"] for row in rows), seats * 3)
                for row in rows:
                    self.assertEqual(row["purpose"], "evaluation_only" if test else "training")
                    self.assertEqual(set(row["input"]), {"features", "month", "goal"})
                    self.assertEqual(len(row["label"]["alternatives"]), 7)
                    self.assertGreaterEqual(row["label"]["gain_over_balanced"], -1e-7)
            saved = json.loads((model / "seal.json").read_bytes())
            self.assertRaises(ValueError, read_training, path / "evaluation", saved)
            result = distill(data, model, path / "train", path / "student")
            self.assertEqual(result["test"]["vs_parent"]["n"], 4)
            comparison = challenge(data, path / "student")
            self.assertAlmostEqual(comparison["second"]["model"], result["test"]["student"]["mean"])
            self.assertGreaterEqual(
                comparison["second"]["planner"] + 1e-6, comparison["second"]["best_constant"]
            )
            train_file = path / "train/train.jsonl"
            lines = train_file.read_text().splitlines()
            train_file.write_text("\n".join(lines[:-1]))
            self.assertRaises(ValueError, read_training, path / "train", saved)
            data["main"]["empires"][0]["stock"][1] += 1
            self.assertRaises(ValueError, export, data, model, path / "wrong")
            self.assertFalse((path / "wrong").exists())
