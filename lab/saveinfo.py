"""Read an authorised Stellaris experiment save without extracting its contents.

The public summary is a strict projection. Player names, empire identifiers,
paths, arbitrary strings, parser excerpts and internal RNG state labels do not
pass through. A single player entry does not prove single-player provenance.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import stat
import struct
import zipfile
import zlib


class SaveError(ValueError):
    """The file cannot be used as a verified text-save baseline."""


_MIB = 1024 * 1024
_MAX_ZIP = 256 * _MIB
_LIMITS = {"meta": 2 * _MIB, "gamestate": 512 * _MIB}
_VERSION = re.compile(r"(?<![0-9.])([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3})(?![0-9.])")
_DATE = re.compile(r"([0-9]{4})\.([0-9]{1,2})\.([0-9]{1,2})")
_BOOL = {"yes": True, "no": False, "true": True, "false": False, "1": True, "0": False}
_FLAGS = {"ironman": "ironman", "is_ironman": "ironman", "ironman_enabled": "ironman",
          "multiplayer": "multiplayer", "is_multiplayer": "multiplayer",
          "multi_player": "multiplayer", "is_multi_player": "multiplayer",
          "singleplayer": "singleplayer", "is_singleplayer": "singleplayer",
          "single_player": "singleplayer", "is_single_player": "singleplayer"}
_ENUMS = {
    "template": {"tiny", "small", "medium", "large", "huge"},
    "shape": {"elliptical", "ring", "spiral_2", "spiral_3", "spiral_4", "spiral_6",
              "bar", "starburst", "cartwheel", "spoked"},
    "difficulty": {"civilian", "cadet", "ensign", "captain", "commodore", "admiral", "grand_admiral"},
    "aggressiveness": {"low", "normal", "high"},
    "scaling": {"scaling_off", "scaling_mid", "scaling_late", "yes", "no"},
    "technology_difficulty_scale": {"scaling_off", "scaling_low", "scaling_normal",
                                    "scaling_high", "scaling_extreme"},
    "crisis_type": {"any", "all", "prethoryn", "unbidden", "contingency", "synth_queen"},
}
_INTS = {"num_empires", "num_advanced_empires", "num_fallen_empires", "num_marauder_empires",
         "num_nomad_empires", "mid_game_start", "end_game_start", "victory_year", "num_guaranteed_colonies"}
_NUMS = {"technology", "traditions", "habitability", "resource_abundance", "naval_capacity_mult",
         "command_limit_galaxy_mult", "crises", "growth_scale", "logistic_ceiling_v2",
         "num_gateways", "num_wormhole_pairs", "num_hyperlanes", "crisis_strength_scale",
         "fallen_empire_strength_scale", "logistics_fleet_upkeep_costs", "logistics_planet_deficit_costs"}
_BOOLS = {"random_empires", "advanced_starts_near_player", "clustered", "ideologies_enabled",
          "difficulty_adjusted_ai_modifiers", "random_fallen_empires", "random_marauder_empires",
          "random_nomad_empires", "random_advanced_empires"}
_KEYS = {"date", "version", "galaxy_seed", "random_seed", "additional_crisis_strength"} | _FLAGS.keys()
_GALAXY = _ENUMS.keys() | _INTS | _NUMS | _BOOLS | _FLAGS.keys() | {"seed", "random_seed", "galaxy_seed"}
_SECTION = {"galaxy", "player", "players", "galactic_object"}
_BAD = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x10\x12\x14-\x1f\x7f]")
# 4.6.2 can serialize icon and colour markup in an event's quoted reward.
# Check complete tokens, including those carried across reader chunks.
_MARKUP = re.compile(rb'\x13[A-Za-z0-9_]{1,128}\x13|\x11[A-Za-z0-9][^\x11\x13"]{0,4096}\x11!')
# In deep blocks only braces outside strings/comments matter. The lone quote
# alternative holds unfinished strings until the next chunk, with a hard cap.
_QUOTED = rb'#[^\r\n]*|"[^"\\]*(?:\\.[^"\\]*)*"'
_DEEP = re.compile(_QUOTED + rb'|[{}"\x11\x13]', re.S)
_TOKENS = re.compile(_QUOTED + rb'|[{}="]|[^\s#{}="]+', re.S)


def _date(value):
    match = _DATE.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise SaveError("invalid game date")
    year, month, day = map(int, match.groups())
    # The game uses 12 thirty-day months, including February.
    if not year or not 1 <= month <= 12 or not 1 <= day <= 30:
        raise SaveError("invalid game date")
    return f"{year:04d}.{month:02d}.{day:02d}"


def _version(value):
    versions = _VERSION.findall(value) if isinstance(value, str) else []
    if len(versions) != 1:
        raise SaveError("invalid game version")
    return versions[0]


def _put(target, key, value):
    if key in target and target[key] != value:
        raise SaveError("conflicting save metadata")
    target[key] = value


def _field(out, section, key, token):
    if len(token) > 256:
        raise SaveError("metadata scalar too long")
    text = token.decode("utf-8")
    if key in _FLAGS:
        flag = _FLAGS[key]
        if text not in _BOOL:
            raise SaveError("invalid game mode flag")
        if flag == "singleplayer":
            _put(out, "multiplayer", not _BOOL[text])
        else:
            _put(out, flag, _BOOL[text])
    elif key == "version":
        _put(out, key, _version(text))
    elif key == "date":
        _put(out, key, _date(text))
    elif key in ("seed", "random_seed", "galaxy_seed"):
        if not re.fullmatch(r"-?[0-9]{1,20}", text) or not -(2**63) <= int(text) < 2**64:
            raise SaveError("invalid seed")
        _put(out, "galaxy_seed" if section == "galaxy" else key, int(text))
    elif key in _ENUMS:
        if text not in _ENUMS[key]:
            raise SaveError("invalid galaxy option")
        _put(out["galaxy"], key, text)
    elif key in _INTS:
        if not re.fullmatch(r"[0-9]{1,9}", text) and not (key == "victory_year" and text == "-1"):
            raise SaveError("invalid galaxy count")
        _put(out["galaxy"], key, int(text))
    elif key in _NUMS or key == "additional_crisis_strength":
        if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,12})?", text):
            raise SaveError("invalid game multiplier")
        number = float(text)
        if key in {"technology", "traditions", "naval_capacity_mult", "command_limit_galaxy_mult"} and not number:
            raise SaveError("invalid zero multiplier")
        if key in {"crises", "crisis_strength_scale"}:
            _put(out["galaxy"], "crises", number)
            _put(out["galaxy"], "crisis_strength_scale", number)
        else:
            _put(out if key == "additional_crisis_strength" else out["galaxy"], key, number)
    elif key in _BOOLS:
        if text not in _BOOL:
            raise SaveError("invalid galaxy boolean")
        _put(out["galaxy"], key, _BOOL[text])


def _parse(stream, member, size, out):
    # All lexical state is local to this ZIP member. Never include input
    # substrings in errors, even for invalid quoted values or unknown keys.
    depth = consumed = 0
    section = key = None
    equal = have_assignment = False
    player_entry = entry_country = flat_country = False
    indexed_entry = entry_name = False
    seen = set()
    carry = b""
    while True:
        chunk = stream.read(_MIB)
        eof = not chunk
        consumed += len(chunk)
        if consumed > size or _BAD.search(chunk):
            raise SaveError("unexpected size or binary content")
        data = carry + chunk
        end = len(data) if eof else data.rfind(b"\n") + 1
        pos = 0
        if end:
            data[:end].decode("utf-8", "strict")
            if consumed == len(data) and data.startswith(b"\xef\xbb\xbf"):
                pos = 3
        while pos < end:
            shallow = (depth == 0 or (depth == 1 and section is not None)
                       or (depth == 2 and player_entry))
            lexer = _TOKENS if shallow else _DEEP
            for match in lexer.finditer(data, pos, end):
                pos = match.end()
                token = match[0]
                if b'\x11' in token or b'\x13' in token:
                    clean = _MARKUP.sub(b'',token)
                    if (member!='gamestate' or shallow or not token.startswith(b'"')
                            or b'\x11' in clean or b'\x13' in clean):
                        raise SaveError("invalid quoted markup")
                if token.startswith(b"#"):
                    continue
                if token == b'"':
                    if eof:
                        raise SaveError("unterminated string")
                    pos = match.start()
                    break
                if token == b"{":
                    if depth == 0:
                        if not equal or key in _KEYS:
                            raise SaveError("invalid top-level block")
                        section = key if key in _SECTION and member == "gamestate" else None
                        if section in ("player", "players"):
                            out.setdefault("player_count", 0)
                            flat_country = False
                        if section == "galactic_object":
                            out.setdefault("system_count", 0)
                        if section == "galaxy":
                            if section in seen:
                                raise SaveError("duplicate galaxy settings")
                            seen.add(section)
                    elif depth == 1 and section:
                        if section in ("player", "players"):
                            # Only anonymous or numerically keyed records, never
                            # aux={...} or unrelated nested country references.
                            player_entry = key is None or key.isdecimal()
                            indexed_entry = section == "players" and key is not None and key.isdecimal()
                            entry_country = entry_name = False
                        elif section == "galactic_object" and key and key.isdecimal():
                            out["system_count"] += 1
                        elif section == "galaxy" and key in _GALAXY:
                            raise SaveError("invalid galaxy scalar")
                    depth += 1
                    if depth > 512:
                        raise SaveError("excessive save nesting")
                    key, equal = None, False
                    if shallow:
                        break
                elif token == b"}":
                    if not depth or equal:
                        raise SaveError("unbalanced save block")
                    if depth == 1 and section == "galaxy" and key in _GALAXY:
                        raise SaveError("missing galaxy setting")
                    if depth == 2 and player_entry:
                        if not entry_country:
                            if not (indexed_entry and entry_name):
                                raise SaveError("missing player country")
                            out["player_count"] += 1
                        player_entry = False
                    depth -= 1
                    key = None
                    if not depth:
                        section = None
                    if depth == 0 or depth == 1 and section or depth == 2 and player_entry:
                        break
                elif shallow:
                    if token == b"=":
                        if equal or key is None:
                            raise SaveError("invalid assignment")
                        equal = have_assignment = True
                    elif equal:
                        fields = _GALAXY if section == "galaxy" else _KEYS if depth == 0 else ()
                        if key in fields:
                            if (section, key) in seen:
                                raise SaveError("duplicate metadata key")
                            seen.add((section, key))
                            _field(out, section, key, token[1:-1] if token.startswith(b'"') else token)
                        elif depth == 2 and indexed_entry and key == "name":
                            entry_name = True
                        elif section in ("player", "players") and key == "country":
                            if not re.fullmatch(rb"[0-9]{1,12}", token):
                                raise SaveError("invalid player country")
                            if (depth == 1 and flat_country) or (depth == 2 and entry_country):
                                raise SaveError("duplicate player country")
                            if depth == 1:
                                flat_country = True
                            else:
                                entry_country = True
                            out["player_count"] += 1
                        elif depth == 0 and member == "gamestate" and key in _SECTION:
                            raise SaveError("expected a settings block")
                        key, equal = None, False
                    else:
                        if depth == 0 and key is not None or section == "galaxy" and key in _GALAXY:
                            raise SaveError("unexpected top-level token")
                        raw_key = token[1:-1] if token.startswith(b'"') else token
                        key = raw_key.decode("ascii") if len(raw_key) <= 128 and raw_key.isascii() else "?"
            else:
                pos = end
                break
            if token == b'"':
                break
        carry = data[pos:]
        if len(carry) > 4 * _MIB:
            raise SaveError("save line or string too long")
        if eof:
            break
    if consumed != size or depth or key is not None or equal or carry or not have_assignment:
        raise SaveError("truncated or empty save member")


def _inspect(file, size):
    if not 22 <= size <= _MAX_ZIP or file.read(4) != b"PK\x03\x04":
        raise SaveError("invalid or oversized save archive")
    # Limit the central directory before ZipFile allocates per-entry objects.
    file.seek(-min(size, 65557), os.SEEK_END)
    tail = file.read(65557)
    offset = tail.rfind(b"PK\x05\x06")
    if offset < 0 or len(tail) - offset < 22:
        raise SaveError("missing ZIP directory")
    disk, start, on_disk, total, length, pos, comment = struct.unpack_from("<4H2IH", tail, offset + 4)
    if (disk or start or on_disk != 2 or total != 2 or length > 65536
            or pos + length + 22 + comment != size or len(tail) - offset != 22 + comment):
        raise SaveError("unexpected save archive layout")
    out = {"galaxy": {}}
    with zipfile.ZipFile(file) as archive:
        entries = archive.infolist()
        if len(entries) != 2 or {e.orig_filename for e in entries} != set(_LIMITS):
            raise SaveError("expected exactly meta and gamestate")
        for entry in entries:
            mode = stat.S_IFMT(entry.external_attr >> 16)
            if (mode not in (0, stat.S_IFREG) or entry.flag_bits & 1
                    or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                    or not 0 < entry.file_size <= _LIMITS[entry.filename]):
                raise SaveError("unsafe or oversized ZIP member")
        for name in ("meta", "gamestate"):
            with archive.open(name) as stream:
                _parse(stream, name, archive.getinfo(name).file_size, out)
            if name == "meta" and not {"version", "date"} <= out.keys():
                raise SaveError("missing game version or date")
    if out.get("player_count", 0) > 1:
        _put(out, "multiplayer", True)
    for key in ("ironman", "multiplayer", "galaxy_seed", "random_seed", "player_count", "system_count"):
        out.setdefault(key, None)
    out["unknown"] = [key for key in ("ironman", "multiplayer", "galaxy_seed", "player_count")
                      if out[key] is None]
    return out


def inspect_save(path, *, expected_version=None, expected_date=None, expected_galaxy=None) -> dict:
    """Inspect a local .sav in place. Unknown flags are None, never false by default.

    Expected version compares the numeric triplet. The result is descriptive,
    not authority to launch: independently confirm a non-Ironman solo baseline.
    """
    try:
        source = Path(path)
        before = source.lstat()
        if source.suffix.lower() != ".sav" or not stat.S_ISREG(before.st_mode):
            raise SaveError("regular .sav file required")
        with source.open("rb") as file:
            if not os.path.samestat(before, os.fstat(file.fileno())):
                raise SaveError("save changed while opening")
            summary = _inspect(file, before.st_size)
            file.seek(0)
            digest = hashlib.sha256()
            remaining = before.st_size
            while remaining:
                block = file.read(min(_MIB, remaining))
                if not block:
                    raise SaveError("save changed during inspection")
                digest.update(block)
                remaining -= len(block)
            after = source.lstat()
            if (not os.path.samestat(before, after) or after.st_size != before.st_size
                    or after.st_mtime_ns != before.st_mtime_ns):
                raise SaveError("save changed during inspection")
    except SaveError:
        raise
    except (OSError, EOFError, TypeError, ValueError, RuntimeError, OverflowError,
            zipfile.BadZipFile, zipfile.LargeZipFile, struct.error, zlib.error):
        raise SaveError("unreadable, binary or corrupt save") from None
    if expected_version is not None and summary["version"] != _version(expected_version):
        raise SaveError("unexpected game version")
    if expected_date is not None and summary["date"] != _date(expected_date):
        raise SaveError("unexpected game date")
    if expected_galaxy is not None:
        if type(expected_galaxy) is not dict:
            raise SaveError("expected galaxy settings must be a dictionary")
        for key, value in expected_galaxy.items():
            actual = summary["galaxy"].get(key)
            if (actual is None or type(value) not in (bool, int, float, str)
                    or (type(actual) is bool) != (type(value) is bool) or actual != value):
                raise SaveError("unexpected or missing galaxy setting")
    return dict(summary, sha256=digest.hexdigest())
