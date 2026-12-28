"""Small, conservative validator for packaged game mods."""
import hashlib
import re
import stat
import zipfile


_ALLOWED = {".txt", ".yml", ".mod", ".md", ".gfx", ".gui"}
_RESERVED = re.compile(r"(?i)(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?$")


def _descriptor(data, label):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{label}: descriptor is not UTF-8") from exc
    result = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^\s#{}]+))\s*', line)
        if m:
            key = m.group(1)
            if key in result:
                raise ValueError(f"{label}: duplicate {key}")
            result[key] = m.group(2) if m.group(2) is not None else m.group(3)
    for key in ("name", "version", "supported_version"):
        if not result.get(key):
            raise ValueError(f"{label}: missing {key}")
    return result


def inspect_mod(path, slug, version):
    """Validate a zip mod and return a JSON-serializable package summary."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", slug) or slug in {".", ".."}:
        raise ValueError("invalid slug")
    if not isinstance(version, str) or not version:
        raise ValueError("invalid version")
    try:
        with open(path, "rb") as f:
            raw = f.read()
        with zipfile.ZipFile(path) as zf:
            infos = zf.infolist()
            names = set()
            folded = set()
            for info in infos:
                name = info.filename
                if not name or "\\" in name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
                    raise ValueError("unsafe archive path")
                parts = name.rstrip("/").split("/")
                if any(p in {"", ".", ".."} or ":" in p or p.rstrip(" .") != p
                       or _RESERVED.fullmatch(p) or re.search(r'[\x00-\x1f<>"|?*]', p)
                       for p in parts):
                    raise ValueError("unsafe archive path")
                if name.rstrip('/').casefold() in folded:
                    raise ValueError("case-insensitive or duplicate path collision")
                folded.add(name.rstrip('/').casefold())
                if info.flag_bits & 1:
                    raise ValueError("encrypted entry")
                mode = (info.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode):
                    raise ValueError("symbolic link entry")
                is_dir = info.is_dir()
                if is_dir:
                    if name != slug + "/" and not name.startswith(slug + "/"):
                        raise ValueError("entry outside mod root")
                elif name != slug + ".mod" and not name.startswith(slug + "/"):
                    raise ValueError("entry outside mod root")
                if not is_dir:
                    ext = "." + name.rsplit(".", 1)[-1].casefold() if "." in name.rsplit("/", 1)[-1] else ""
                    if ext not in _ALLOWED:
                        raise ValueError("disallowed file type")
                names.add(name)
            outer_name = slug + ".mod"
            inner_name = slug + "/descriptor.mod"
            if outer_name not in names or inner_name not in names:
                raise ValueError("missing outer or inner descriptor")
            if zf.testzip() is not None:
                raise ValueError('bad CRC')
            outer = _descriptor(zf.read(outer_name), "outer descriptor")
            inner = _descriptor(zf.read(inner_name), "inner descriptor")
            for key in ("name", "version", "supported_version"):
                if outer[key] != inner[key]:
                    raise ValueError(f"descriptor {key} mismatch")
            if outer["version"] != version:
                raise ValueError("unexpected version")
            if outer.get("path") != "mod/" + slug:
                raise ValueError("invalid outer path")
            if "path" in inner:
                raise ValueError("inner descriptor must not contain path")
            files = sum(not i.is_dir() for i in infos)
            return dict(slug=slug, name=outer["name"], version=outer["version"],
                        supported_version=outer["supported_version"], file_count=files,
                        sha256=hashlib.sha256(raw).hexdigest())
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise ValueError("invalid or unreadable zip") from exc
