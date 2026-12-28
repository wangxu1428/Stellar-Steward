import csv
from fractions import Fraction
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

import av
from PIL import Image

from research import corpus35 as c
from research.frames35 import timestamp, video_id, cuts


def movie(path, pts=(5000, 5080, 5200, 5240, 5480)):
    with av.open(str(path), "w") as mux:
        stream = mux.add_stream("ffv1", rate=25)
        stream.width, stream.height = 80, 48
        stream.pix_fmt = "yuv420p"
        stream.time_base = stream.codec_context.time_base = Fraction(1, 1000)
        for i, t in enumerate(pts):
            image = Image.new("RGB", (80, 48), (10+40*i, 20, 30))
            f = av.VideoFrame.from_image(image)
            f.pts = t
            f.time_base = Fraction(1, 1000)
            mux.mux(stream.encode(f))
        mux.mux(stream.encode())


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = Path("work/tmp")
        tmp.mkdir(parents=True, exist_ok=True)
        temp = TemporaryDirectory(dir=tmp)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.inbox, self.media, self.store = [self.root/name for name in ("incoming","media","store")]
        (self.inbox/"G1").mkdir(parents=True)
        self.media.mkdir()
        self.path = self.media/"abcdefghijk.mkv"
        self.review = self.root/"approved.csv"
        self.s = dict(step_id="S01", decision_type="research", date="2200.02.30",
                      outcome_date="2200.03.01", observed={"stocks":{"energy":0}},
                      after={"stocks":{"energy":4}}, locator="00:00:00.199",
                      outcome_locator="00:00:00.200", options=["alpha","beta"],
                      options_source="visible", options_complete=True, chosen="beta",
                      atomic=True, execution="observed", outcome_leak_checked=True)
        self.g = dict(game_id="G1", schema_version=2, lineage_id="origin", version="4.6.2",
                      source_kind="video", source_url="https://youtu.be/abcdefghijk",
                      settings={}, empire={}, steps=[self.s])
        self.file = self.inbox/"G1/game.json"
        self.manifest = self.inbox/"frames.csv"

    def prepare(self, **changes):
        self.file.write_text(c.dump(self.g), encoding="utf8")
        row = {k:self.g[k] for k in ["game_id","lineage_id","source_url"]}
        row.update({k:self.s[k] for k in ["step_id","locator","outcome_locator"]})
        row.update(changes)
        with self.manifest.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            w.writeheader()
            w.writerow(row)

    def run_batch(self, review=None):
        result = c.build(self.inbox, self.media, self.store, review=review)
        self.snapshot = self.store/result["snapshot"]
        return result

    def approve(self):
        self.assertEqual(self.run_batch()["candidates"], 1)
        self.review.write_bytes((self.snapshot/"review.csv").read_bytes().replace(b",,", b",approve,"))
        return self.run_batch(self.review)

    def test_time_format(self):
        self.assertEqual(timestamp("02:59:43"), 10783000)
        self.assertEqual(timestamp("00:03:22.1"), 202100)
        for bad in [None, "3:02", "00:60:00", "00:00:60", "00:01:01.0034", "-1:00:00"]:
            with self.assertRaises(ValueError):
                timestamp(bad)
        self.assertEqual(video_id("https://www.youtube.com/watch?v=abcdefghijk&t=10"),"abcdefghijk")

    def test_vfr_and_offset(self):
        movie(self.path)
        result = {ms:info for ms, _, info in cuts(self.path,[0,79,80,199,200,480,520,62000])}
        self.assertEqual([result[i]["frame_ms"] for i in [0,79,80,199,200,480]], [0,0,80,80,200,480])
        self.assertEqual(result[199]["origin"],"5")
        self.assertEqual(result[199]["end_ms"],200)
        for ms in [520,62000]:
            self.assertIn("error", result[ms])

    def test_review_freeze_and_replay(self):
        self.prepare()
        raw = self.file.read_bytes()
        self.assertIn("missing_media",self.run_batch()["flags"])
        movie(self.path)
        self.assertEqual(self.run_batch()["approved"],0)
        r = self.approve()
        self.assertEqual(r["approved"],1)
        self.assertEqual(r,self.run_batch(self.review))
        self.assertEqual(raw,self.file.read_bytes())
        split = c.demos33.partition("origin")
        self.assertEqual(json.loads((self.snapshot/(split+".jsonl")).read_bytes()),
                         dict(inputs={k:self.s[k] for k in ["date","observed","options"]},label="beta"))
        self.assertTrue(all(not (self.snapshot/(k+".jsonl")).read_bytes()
                            for k in {"train","dev","blind"}-{split}))
        with Image.open(self.snapshot/"G1/frames/S01-before.png") as img:
            self.assertAlmostEqual(img.getpixel((0,0))[0],50,delta=4)
        self.s["chosen"] = "alpha"
        self.prepare()
        with self.assertRaisesRegex(ValueError,"stale"):
            self.run_batch(self.review)
        db = sqlite3.connect(self.store/"corpus.sqlite")
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT count(*) FROM examples").fetchone()[0],1)
        self.run_batch()
        self.assertEqual(db.execute("SELECT count(*) FROM examples").fetchone()[0],0)

    def test_negative(self):
        movie(self.path)
        self.prepare(locator="00:00:00.100")
        self.assertIn("csv_time_mismatch", self.run_batch()["flags"])
        for changes, flag in [
            (dict(outcome_locator="00:00:00.198"), "video_order"),
            (dict(outcome_locator="00:00:09"), "after_outside_video"),
            (dict(outcome_locator="00:00:00.199", locator="00:00:00.180"), "identical_frames"),
            (dict(date=None),"date"), (dict(outcome_leak_checked=False),"leak_review"),
            (dict(options_complete=False),"menu_unverified"),
            (dict(observed={"chosen":"alpha"}),"before"),
            (dict(observed={"stocks":{"chosen":"alpha"}}),"nested_label"),
            (dict(outcome_date="2200.01.01"),"time_after")]:
            with self.subTest(flag=flag):
                self.g["steps"]=[dict(self.s,**changes)]
                self.prepare(**{k:v for k,v in changes.items() if "locator" in k})
                result=self.run_batch()
                self.assertIn(flag,result["flags"])
                self.assertEqual(result["candidates"],0)

    def test_lineage_and_ids(self):
        self.prepare()
        self.run_batch()
        self.g["source_url"]="https://www.youtube.com/watch?v=abcdefghijk"
        self.g["lineage_id"]="changed"
        self.prepare()
        with self.assertRaisesRegex(ValueError,"lineage"):
            self.run_batch()
        self.s["step_id"]="../file"
        self.prepare()
        with self.assertRaisesRegex(ValueError,"identifier"):
            self.run_batch()

    def test_duplicate_or_orphan_csv(self):
        self.prepare()
        with self.manifest.open("a",encoding="utf8") as f:
            f.write(self.manifest.read_text(encoding="utf-8-sig").splitlines()[1]+"\n")
        with self.assertRaisesRegex(ValueError,"duplicate"):
            self.run_batch()
        self.prepare(step_id="S02")
        with self.assertRaisesRegex(ValueError,"unmatched"):
            self.run_batch()

    def test_media_substitution_invalidates_review(self):
        self.prepare()
        movie(self.path)
        self.approve()
        movie(self.path, (5000, 5050, 5100, 5200, 5480))
        with self.assertRaisesRegex(ValueError, "stale"):
            self.run_batch(self.review)

    def test_long_gop(self):
        # Independent oracle from sequential decoding, including reordered frames.
        import imageio_ffmpeg
        import subprocess
        self.path = self.path.with_suffix(".mp4")
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi",
                        "-i", "testsrc2=size=160x96:rate=30000/1001:duration=5", "-g", "60",
                        "-bf", "3", "-c:v", "libx264", "-an", str(self.path)], check=True)
        with av.open(str(self.path)) as raw:
            ref = [(float(f.time)*1000, f.to_image().tobytes()) for f in raw.decode(video=0)]
        from io import BytesIO
        for ms, data, info in cuts(self.path, [0, 33, 34, 1000, 1999, 2002, 2003, 4570]):
            at, pixels = max((t, b) for t, b in ref if t <= ms+1e-8)
            self.assertAlmostEqual(at, info["frame_ms"], places=5)
            with Image.open(BytesIO(data)) as image:
                self.assertEqual(pixels, image.tobytes())

    def test_all_splits(self):
        found = set()
        for i in range(100):
            family = "family"+str(i)
            split = c.demos33.partition(family)
            if split in found:
                continue
            self.store = self.root/split
            self.g["lineage_id"] = family
            movie(self.path)
            self.prepare()
            self.assertEqual(self.approve()["splits"], {split:1})
            self.assertEqual(bool((self.snapshot/"train.jsonl").read_bytes()), split=="train")
            found.add(split)
        self.assertEqual(found, {"train","dev","blind"})

    def test_cache_validation(self):
        from research.evidence36 import attach
        movie(self.path)
        self.prepare()
        root = self.media/"abcdefghijk.frames"
        root.mkdir()
        index = dict(id="abcdefghijk", frames={})
        for ms, data, rec in cuts(self.path, [199,200]):
            index["frames"][str(ms)] = rec
            (root/f"{ms}.png").write_bytes(data)
        meta = root/"index.json"
        meta.write_text(c.dump(index))
        result = self.run_batch()
        self.assertEqual(result["frames"], 2)
        data = dict(game="G1",step="S01",frames=[("local",199,"2200.02.30")],
                    facts={"phase":"before"})
        def record(*rows):
            return attach(self.store,result["snapshot"],{"local":self.media},rows)
        with self.assertRaisesRegex(ValueError, "missing frame"):
            record(data,dict(data, frames=[("local",198,None)]))
        self.assertEqual(record(data),1)
        self.assertEqual(record(data),0)
        db=sqlite3.connect(self.store/"corpus.sqlite")
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT count(*) FROM examples").fetchone()[0],0)
        index["frames"]["199"]["pts"] += 1
        meta.write_text(c.dump(index))
        with self.assertRaisesRegex(ValueError, "cached evidence"):
            self.run_batch()
        index["frames"]["199"]["pts"] -= 1
        meta.write_text(c.dump(index))
        (root/"199.png").write_bytes(b"truncated")
        with self.assertRaisesRegex(ValueError, "cached evidence"):
            self.run_batch()
