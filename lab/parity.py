"""Read-only difficulty probe for paired Stellaris 4.6.2 country events.

Compare the same human empire in two clones of the same isolated input
save. Run both samples on the same settled game date. A matched pair only
establishes what these channels saw at that time, never who controlled the
country or what happened before or after. No economies or modifiers change.
"""
from __future__ import annotations

import math
import re


class ParityError(ValueError):
    """Malformed, out-of-order or incomplete parity log."""


# Data source: common/static_modifiers/00_static_modifiers.txt, lines 106-220.
# Ensign has an empty playable modifier. The NPC family is not the ordinary
# AI economic package. The last two player modifiers belong to easier modes.
_NAMED = tuple("difficulty_" + k for k in (
    "grand_admiral", "admiral", "commodore", "captain",
    "cadet_player", "civilian_player", "grand_admiral_npc", "admiral_npc",
    "commodore_npc", "captain_npc", "ensign_npc",
))
_FLAGS = {
    "is_ai": "is_ai = yes",
    "grand_admiral": "is_difficulty = 6",
    "is_subject": "is_subject = yes",
    "is_ironman": "is_ironman = yes",
    "is_multiplayer": "is_multiplayer = yes",
}
# Raw additive modifier values, not percentages displayed by the UI.
# difficulty_modifier_mult is conditional on the galaxy setting. It is
# observed but intentionally not part of the unconditional economic vector.
GA_BONUS = {
    "station_gatherers_produces_mult": 1,
    "station_researchers_produces_mult": 1,
    "pop_bonus_workforce_mult": 1,
    "country_naval_cap_mult": 1,
    "ships_upkeep_mult": -0.4,
    "starbase_shipyard_build_cost_mult": -0.4,
    "pop_resettlement_cost_mult": -1,
    "planet_stability_add": 20,
    "country_resource_max_add": 10000,
    "planet_resettlement_unemployed_mult": 1,
    "planet_resettlement_unemployed_destination_mult": 1,
}
_MODS = tuple(GA_BONUS) + (
    "difficulty_modifier_mult", "planet_jobs_produces_mult",
    "all_technology_research_speed", "country_physics_tech_research_speed",
    "country_society_tech_research_speed", "country_engineering_tech_research_speed",
    "ship_weapon_damage", "ship_hull_mult", "ship_armor_mult", "ship_shield_mult",
)
_CONTEXT = ("days_passed", "num_owned_colonies", "num_ships",
            "used_naval_capacity_integer", "max_naval_capacity")
# check_galaxy_setup_value exposes these names in the 4.6.2 trigger docs.
_SETUP = ("crisis_strength_scale", "tech_costs_scale")
_NUMBERS = _MODS + _CONTEXT + _SETUP
_TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")


def _marker(tag):
    if type(tag) is not str or not _TAG.fullmatch(tag):
        raise ParityError("invalid run tag")
    return f"SST_PARITY|{tag}|"


def _loc(k):
    i, j = divmod(_NUMBERS.index(k), 26)
    return "GetSstpr" + chr(97 + i) + chr(97 + j)


def parity_files() -> dict[str, str]:
    """Return supplemental mod-relative files. No game directory access."""
    script, loc = [], []
    for k in _NUMBERS:
        if k in _SETUP:
            value = ("complex_trigger_modifier = { trigger = check_galaxy_setup_value "
                     "parameters = { setting = " + k + " } mode = add }")
        else:
            value = "add = " + ("modifier:" if k in _MODS else "trigger:") + k
        script.append(f"sstpr_{k} = {{ base = 0 {value} }}")
        loc.append(f"defined_text = {{ name = {_loc(k)} value = value:sstpr_{k} }}")
    return {"common/script_values/sstlab_parity.txt": "\n".join(script) + "\n",
            "common/scripted_loc/sstlab_parity.txt": "\n".join(loc) + "\n"}


def parity_effect(tag: str = "checkpoint") -> str:
    """Embed inside a country event. All branches only write log lines."""
    marker = _marker(tag)

    def log(record):
        return f'log = "{marker}{record}"'

    def check(kind, key, condition):
        path = f"{kind}|{key}|"
        return (f"if = {{ limit = {{ {condition} }} {log(path+'1')} }} "
                f"else = {{ {log(path+'0')} }}")

    lines = [log("BEGIN|[GetDate]|1")]
    lines.extend(check("FLAG", k, condition) for k, condition in _FLAGS.items())
    lines.extend(check("HAS", k, "has_modifier = " + k) for k in _NAMED)
    lines.extend(log(f"VALUE|{k}|[This.{_loc(k)}]") for k in _NUMBERS)
    lines.append(log("END|[GetDate]"))
    return "\n".join(lines) + "\n"

_DATE = re.compile(r"([0-9]{4})\.([0-9]{1,2})\.([0-9]{1,2})")
_HEADER = re.compile(
    r"(?:\[[^\[\]\r\n]{1,100}\]\s*:?\s*){0,4}?"
    r"(?:\[([0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2})\] Log effect, file: [A-Za-z0-9_./\\ -]{1,180} line: [0-9]{1,9}\.)?"
)
_NUM = re.compile(r"[+-]?[0-9]{1,12}(?:\.[0-9]{1,10})?")
_HASH = re.compile(r"[a-fA-F0-9]{64}")
_SCHEMA = {"FLAG": tuple(_FLAGS), "HAS": _NAMED, "VALUE": _NUMBERS}


def _date(text):
    match = _DATE.fullmatch(text)
    if not match:
        raise ParityError("invalid game date")
    year, month, day = map(int, match.groups())
    if not year or not 1 <= month <= 12 or not 1 <= day <= 30:
        raise ParityError("invalid game date")
    return f"{year:04d}.{month:02d}.{day:02d}"


def _read(kind, key, text):
    if text == "?":
        return None
    if kind != "VALUE":
        if text not in ("0", "1"):
            raise ParityError("invalid parity flag")
        return text == "1"
    if not _NUM.fullmatch(text):
        raise ParityError("invalid parity number")
    value = float(text)
    if key in _CONTEXT and (value < 0 or not value.is_integer()):
        raise ParityError("invalid country counter")
    return int(value) if value.is_integer() else value


def _summary(tag, date, records):
    def group(kind, keys):
        return {key: records.get((kind, key)) for key in keys}
    flags = group("FLAG", _FLAGS)
    named = group("HAS", _NAMED)
    active = [k for k in _NAMED if named[k] is True]
    missing = [key for kind, keys in _SCHEMA.items() for key in keys if records.get((kind, key)) is None]
    return dict(tag=tag, date=date, **flags, has_modifier=named, modifiers=group("VALUE", _MODS),
                context=group("VALUE", _CONTEXT + _SETUP), unknown=missing, active=active,
                status="boosted" if active else "unknown", controller_verified=False,
                reasons=["active:" + k for k in active] or ["missing_evidence" if missing else "paired_control_required"])


def parse_parity_series(log_text: str, tag: str = "checkpoint") -> list[dict]:
    """Read marked frames. Missing channels remain unknown, never default to zero."""
    marker = _marker(tag)
    if not isinstance(log_text, str):
        raise ParityError("decoded log text required")
    date = None
    series = []
    for line in log_text.lstrip("\ufeff").splitlines():
        if marker not in line:
            continue
        header, _, payload = line.partition(marker)
        if len(header) > 700 or len(payload) > 256:
            raise ParityError("invalid parity framing")
        match = _HEADER.fullmatch(header.strip())
        if not match:
            raise ParityError("invalid parity header")
        kind, *fields = payload.strip().split("|")
        if kind == "BEGIN":
            if date is not None or len(fields) != 2 or fields[1] != "1":
                raise ParityError("overlapping or unsupported parity probe")
            date, records = _date(fields[0]), {}
            if series and date <= series[-1]["date"]:
                raise ParityError("repeated or unordered game date")
        if date is None or match[1] and _date(match[1]) != date:
            raise ParityError("missing or mismatched game date")
        if kind == "END":
            if len(fields) != 1 or _date(fields[0]) != date:
                raise ParityError("invalid parity end")
            series.append(_summary(tag, date, records))
            date = None
        elif kind != "BEGIN":
            if len(fields) != 2 or fields[0] not in _SCHEMA.get(kind, ()):
                raise ParityError("unknown parity record")
            key, raw = fields
            if (kind, key) in records:
                raise ParityError("duplicate parity record")
            records[kind, key] = _read(kind, key, raw)
    if date is not None:
        raise ParityError("incomplete parity probe")
    return series


def parse_parity(log_text: str, tag: str = "checkpoint") -> dict:
    series = parse_parity_series(log_text, tag)
    if len(series) != 1:
        raise ParityError("expected exactly one parity measurement")
    return series[0]


def _complete(row):
    if not isinstance(row, dict) or not isinstance(row.get("date"), str):
        return False
    if any(type(row.get(k)) is not bool for k in _FLAGS):
        return False
    for name, keys in (("has_modifier", _NAMED), ("modifiers", _MODS), ("context", _CONTEXT + _SETUP)):
        data = row.get(name)
        if not isinstance(data, dict):
            return False
        for key in keys:
            value = data.get(key)
            if name == "has_modifier":
                if type(value) is not bool:
                    return False
            elif type(value) not in (int, float) or not math.isfinite(value):
                return False
    return True


def compare_parity(player: dict, automated: dict, *, player_sha256=None, automated_sha256=None) -> dict:
    """Compare snapshots with separately observed pre-launch baseline hashes.

    A negative finding is limited to the sampled country, instant, named
    modifiers and measured aggregates. Neither is_ai nor economic activity
    establishes that the automation command actually ran.
    """
    result = dict(status="unknown", controller_verified=False, reasons=[], delta={})

    def finish(status, *reasons):
        result.update(status=status, reasons=list(reasons))
        return result

    if isinstance(automated, dict) and isinstance(automated.get("has_modifier"), dict):
        named = [k for k in _NAMED if automated["has_modifier"].get(k) is True]
        if named:
            return finish("boosted", *("active:" + k for k in named))
    if not _complete(player) or not _complete(automated):
        return finish("unknown", "missing_evidence")
    if (not isinstance(player_sha256, str) or not _HASH.fullmatch(player_sha256)
            or not isinstance(automated_sha256, str) or not _HASH.fullmatch(automated_sha256)
            or player_sha256.lower() != automated_sha256.lower()):
        return finish("unknown", "unmatched_input_save")
    if player["is_ai"] or any(player["has_modifier"].values()):
        return finish("unknown", "invalid_human_control")
    if player["date"] != automated["date"]:
        return finish("unknown", "different_dates")
    for row in (player, automated):
        ctx = row["context"]
        if (row["is_ironman"] or row["is_multiplayer"] or not row["grand_admiral"]
                or ctx["crisis_strength_scale"] != 25 or ctx["tech_costs_scale"] <= 0):
            return finish("unknown", "unexpected_scenario")
        if ctx["num_owned_colonies"] <= 0 or ctx["max_naval_capacity"] <= 0:
            return finish("unknown", "unsettled_country")
    # A positive capacity delta is not by itself evidence of difficulty
    # bonuses: freshly loaded 4.6.2 games can report an inflated first tick.
    a, b = player["context"], automated["context"]
    if (player["is_subject"] != automated["is_subject"]
            or any(a[k] != b[k] for k in a if k != "max_naval_capacity")):
        return finish("unknown", "different_context")
    delta = {k: round(automated["modifiers"][k] - player["modifiers"][k], 9) for k in _MODS}
    result["delta"] = delta
    if all(abs(delta[k] - expected) <= 0.0001 for k, expected in GA_BONUS.items()):
        return finish("boosted", "grand_admiral_economic_delta")
    if a["max_naval_capacity"] != b["max_naval_capacity"] or any(delta.values()):
        return finish("unknown", "unexplained_difference")
    if not any(player["modifiers"].values()):
        return finish("unknown", "unconfirmed_modifier_readout")
    state = "no_observed_bonus" if automated["is_ai"] else "no_observed_bonus_on_human_country"
    return finish(state, "matched_snapshot_only", "controller_not_verified")
