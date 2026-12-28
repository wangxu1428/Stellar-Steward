"""Optional, explicit video-only import. No accounts, audio, persistent URLs or cookies."""
from contextlib import closing
from fractions import Fraction
from hashlib import sha256
from io import RawIOBase
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from .frames35 import cuts, video_id


class Ranges(RawIOBase):
    """Present the original video timeline to libav, with no clip/remux time shift."""
    def __init__(self, ydl, info):
        self.ydl, self.info = ydl, info
        self.size = int(info["filesize"])
        self.pos = self.start = self.total = 0
        self.block = b""

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        new = (0, self.pos, self.size)[whence] + offset
        if new < 0:
            raise OSError("negative position")
        self.pos = new
        return new

    def read(self, n=-1):
        from yt_dlp.networking import Request
        if self.pos >= self.size or n == 0:
            return b""
        if not self.start <= self.pos < self.start + len(self.block):
            end = min(self.pos + (1 << 20), self.size) - 1
            headers = dict(self.info["http_headers"], Range=f"bytes={self.pos}-{end}")
            req = Request(self.info["url"], headers=headers)
            with self.ydl.urlopen(req) as r:
                if r.status != 206 or r.headers.get("Content-Range") != f"bytes {self.pos}-{end}/{self.size}":
                    raise OSError("unexpected media range")
                data = r.read(end-self.pos+1)
            if len(data) != end-self.pos+1:
                raise OSError("short media read")
            self.start, self.block = self.pos, data
            self.total += len(data)
        i = self.pos - self.start
        block = self.block[i:] if n < 0 else self.block[i:i+n]
        self.pos += len(block)
        return block


def prepare(folder, source, times):
    from yt_dlp import YoutubeDL
    url = "https://www.youtube.com/watch?v=" + source
    if video_id(url) != source:
        raise ValueError("bad ID")
    final = folder / (source+".frames")
    if final.exists():
        raise FileExistsError("existing frame cache")
    opts = dict(quiet=True, no_warnings=True, noplaylist=True, cachedir=False,
                format="bestvideo[acodec=none][protocol=https]", retries=0,
                extractor_retries=0, socket_timeout=20)
    with YoutubeDL(opts) as y, TemporaryDirectory(dir=folder, prefix="cut-") as tmp:
        info = y.extract_info(url, download=False)
        u = urlsplit(info["url"])
        if not (info["id"] == source and u.scheme == "https" and u.hostname.endswith(".googlevideo.com")
                and info.get("acodec") == "none" and info.get("filesize") and not info.get("is_live")
                and not info.get("has_drm") and info.get("availability") in (None, "public", "unlisted")):
            raise ValueError("expected available video-only media")
        meta = {k:info[k] for k in ("id","format_id","width","height","duration","filesize")}
        meta["frames"] = {}
        stage = Path(tmp)/"frames"
        stage.mkdir()
        with closing(Ranges(y,info)) as stream:
            for ms, body, record in cuts(stream, times):
                if body is None:
                    raise ValueError(record["error"])
                (stage/f"{ms}.png").write_bytes(body)
                meta["frames"][str(ms)] = record
            meta["read_bytes"] = stream.total
        (stage/"index.json").write_text(json.dumps(meta,sort_keys=True), encoding="utf8")
        stage.rename(final)
    return len(meta["frames"]), meta["read_bytes"]


def cached(folder, source, times):
    from PIL import Image
    root = folder/(source+".frames")
    data = json.loads((root/"index.json").read_bytes())
    if data["id"] != source:
        raise ValueError("wrong cached video")
    for ms in sorted(times):
        rec = data["frames"].get(str(ms))
        if rec is None:
            yield ms, None, dict(error="missing_cached_frame")
            continue
        path = root/f"{ms}.png"
        if path.resolve().parent != root.resolve() or root.resolve().parent != folder.resolve():
            raise ValueError("outside media folder")
        body = path.read_bytes()
        presentation = 1000 * (rec["pts"] * Fraction(rec["time_base"]) - Fraction(rec["origin"]))
        if (rec["request_ms"] != ms or float(presentation) != rec["frame_ms"]
                or not rec["frame_ms"] <= ms < rec["end_ms"]
                or sha256(body).hexdigest() != rec["sha256"]):
            raise ValueError("invalid cached evidence")
        with Image.open(path) as image:
            if image.format != "PNG" or image.size != (rec["width"],rec["height"]):
                raise ValueError("invalid image")
            image.verify()
        yield ms, body, rec


def main():
    import argparse
    from collections import defaultdict
    from .corpus35 import reconcile
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inbox", type=Path, required=True)
    parser.add_argument("--prior", type=Path)
    parser.add_argument("--media", type=Path, required=True)
    parser.add_argument("--video", action="append", required=True, help="Explicit permitted video ID")
    args = parser.parse_args()
    _, records = reconcile(args.inbox, args.prior)
    requested = defaultdict(set)
    for r in records.values():
        if "times" in r:
            requested[r["video"]].update(r["times"].values())
    if set(args.video) - requested.keys():
        parser.error("requested ID missing from validated time pairs")
    args.media.mkdir(parents=True, exist_ok=True)
    for source in dict.fromkeys(args.video):
        times = requested[source]
        if (args.media/(source+".frames")).exists():
            for ms, data, _ in cached(args.media, source, times):
                if data is None:
                    raise ValueError("new timestamps need a fresh media directory")
            print(source, "verified cache", len(times))
        else:
            try:
                count, size = prepare(args.media, source, times)
            except Exception as exc:
                # Remote exceptions may contain short-lived stream URLs.
                raise SystemExit(source + " failed: " + type(exc).__name__) from None
            print(source, "frames", count, "bytes read", size)


if __name__ == "__main__":
    main()
