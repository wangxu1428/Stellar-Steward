"""Cut local video by presentation timestamp, with an audit trail for each PNG."""
from fractions import Fraction
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit


def timestamp(value):
    m = re.fullmatch(r"([0-9]{2,}):([0-5][0-9]):([0-5][0-9])(?:\.([0-9]{1,3}))?",
                     value if isinstance(value, str) else "")
    if not m:
        raise ValueError("expected HH:MM:SS[.mmm]")
    h, minute, second, fraction = m.groups()
    return ((int(h)*60 + int(minute))*60 + int(second))*1000 + int((fraction or "").ljust(3, "0"))


def video_id(url):
    u = urlsplit(url)
    if u.scheme != "https" or u.username or u.password:
        raise ValueError("invalid video source")
    if u.hostname in ("www.youtube.com", "youtube.com", "m.youtube.com") and u.path == "/watch":
        ids = parse_qs(u.query).get("v", [])
    elif u.hostname == "youtu.be":
        ids = [u.path[1:]]
    else:
        raise ValueError("unsupported video link")
    if len(ids) != 1 or not re.fullmatch(r"[a-zA-Z0-9_-]{11}", ids[0]):
        raise ValueError("ambiguous video ID")
    return ids[0]


def digest(path):
    result = sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            result.update(chunk)
    return result.hexdigest()


def media_file(folder, key):
    # Only operator-provided files. Never interpret paths/commands from the spreadsheet.
    matches = [f for f in folder.iterdir() if f.is_file() and
               f.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov") and
               (f.stem == key or f.stem.endswith("[" + key + "]"))]
    if not matches:
        raise ValueError("missing_media")
    if len(matches) != 1 or matches[0].resolve().parent != folder.resolve():
        raise ValueError("ambiguous_media")
    return matches[0]


def _scale(obj):
    return Fraction(obj.time_base.numerator, obj.time_base.denominator)


def _at(container, video, origin, milliseconds):
    """Return the displayed frame, never round up to a later action."""
    target = origin + Fraction(milliseconds, 1000)
    target_tick = target // _scale(video)
    container.seek(target_tick, stream=video, backward=True, any_frame=False)
    prev = None
    for frame in container.decode(video):
        if frame.pts is None:
            raise ValueError("missing_pts")
        pts = frame.pts * _scale(frame)
        if prev is not None and pts <= prev.pts * _scale(prev):
            raise ValueError("unordered_pts")
        if pts > target:
            if prev is None:
                raise ValueError("no_frame_before_target")
            return prev, pts
        prev = frame
    if prev is not None:
        duration = getattr(prev, "duration", 0) or 0
        end = (prev.pts + duration) * _scale(prev)
        if target < end or target == prev.pts * _scale(prev):
            return prev, end
    raise ValueError("outside_video")


def cuts(path, times):
    """Decode only requested keyframe spans. Input times are integral milliseconds."""
    import av
    source = str(path) if isinstance(path, (str, Path)) else path
    with av.open(source, options={"protocol_whitelist": "file"}) as container:
        if not container.streams.video:
            raise ValueError("missing_video_stream")
        stream = container.streams.video[0]
        if container.start_time is not None:
            origin = Fraction(container.start_time, av.time_base)
        elif stream.start_time is not None:
            origin = stream.start_time * _scale(stream)
        else:
            raise ValueError("unknown_timeline_origin")
        for ms in sorted(set(times)):
            try:
                frame, end = _at(container, stream, origin, ms)
                image = frame.to_image()
                body = BytesIO()
                image.save(body, format="PNG")
                data = body.getvalue()
                start = frame.pts * _scale(frame) - origin
                info = dict(request_ms=ms, pts=frame.pts, time_base=str(_scale(frame)),
                            origin=str(origin), frame_ms=float(start*1000),
                            end_ms=float((end-origin)*1000), lag_ms=float(ms-start*1000),
                            width=image.width, height=image.height,
                            sha256=sha256(data).hexdigest())
            except ValueError as exc:
                yield ms, None, dict(error=str(exc))
            except av.error.FFmpegError:
                yield ms, None, dict(error="decode_error")
            else:
                yield ms, data, info
