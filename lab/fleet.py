"""Native fleet telemetry for an isolated Stellaris country event.

Measures the engine's fleet_power trigger, not battle results or UI pixels.
An empire's fleet_power is recorded separately, never used to fill in missing
fleet rows. Research fields are monthly net research income, not technology
speed, stored progress or effective time to completion.
"""
from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP


class MeasurementError(ValueError):
    """Malformed, ambiguous or incomplete measurement."""


_PREFIX = "SST_FLEET"
_BRANCHES = ("physics", "society", "engineering")
_TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")


def _tag(value):
    if type(value) is not str or not _TAG.fullmatch(value):
        raise MeasurementError("invalid run tag")
    return value


def measurement_files() -> dict[str, str]:
    """Direct scripted localization retains the native trigger precision."""
    values = {
        "power": "base = 0 add = trigger:fleet_power",
        "used": "base = 0 add = trigger:used_naval_capacity_integer",
        "cap": "base = 0 add = trigger:max_naval_capacity",
    }
    for branch in _BRANCHES:
        values[branch] = ("base = 0 complex_trigger_modifier = { trigger = resource_income_compare "
                          "parameters = { resource = " + branch + "_research } mode = add }")
    code = "".join(f"sstlf_{k} = {{ {body} }}\n" for k, body in values.items())
    loc = "".join(f"defined_text = {{ name = GetSstlf{k} value = value:sstlf_{k} }}\n"
                  for k in values)
    return {"common/script_values/sstlab_fleet.txt": code,
            "common/scripted_loc/sstlab_fleet.txt": loc}


def measurement_effect(tag: str = "checkpoint") -> str:
    """Inline country effect. Power is read on the fleet, never via prev."""
    marker = f"{_PREFIX}|{_tag(tag)}|"
    # An explicit version prevents ingestion of the earlier zero-producing
    # probe. Only the ordinal lives on the owner, and is cleared immediately.
    return f"""log = "{marker}BEGIN|[GetDate]|2"
set_variable = {{ which = sstlf_count value = 0 }}
every_owned_fleet = {{
    limit = {{
        is_owned_by = prev
        has_ship_owner_type = country
        is_alliance_fleet = no
        is_mobile = yes
        is_ship_class = shipclass_military
    }}
    owner = {{ change_variable = {{ which = sstlf_count value = 1 }} }}
    log = "{marker}ROW|[This.Owner.sstlf_count]|[This.GetSstlfpower]"
}}
log = "{marker}COUNT|[This.sstlf_count]"
clear_variable = sstlf_count
log = "{marker}COUNTRY|[This.GetSstlfpower]"
log = "{marker}NAVAL|[This.GetSstlfused]|[This.GetSstlfcap]"
log = "{marker}RESEARCH|[This.GetSstlfphysics]|[This.GetSstlfsociety]|[This.GetSstlfengineering]"
log = "{marker}END|[GetDate]"
"""


# Only accept exact, complete records. The engine prepends bracketed
# timestamps/source identifiers, which are never echoed or retained.
_LOG_PREFIX = re.compile(
    r"(?:\[[^\[\]\r\n]{1,120}\][ \t]*:?[ \t]*){0,6}"
    r"(?:Log effect, file: [a-zA-Z0-9_./\\ -]{1,192} line: [0-9]{1,9}\.)?"
)
_LOG_DATE = re.compile(r"\[([0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2})\]\s*Log effect,")
_INTEGER = re.compile(r"[+-]?[0-9]{1,13}(?:\.0{1,6})?")
_DATE = re.compile(r"([0-9]{4})\.([0-9]{1,2})\.([0-9]{1,2})")
_DATE_ZH = re.compile(r"([0-9]{4})年\s*([0-9]{1,2})月\s*([0-9]{1,2})日")
_NUMBER = re.compile(r"[+-]?[0-9]{1,12}(?:\.[0-9]{1,9})?")
_ORDER = ("COUNT", "COUNTRY", "NAVAL", "RESEARCH", "END")
_SIZES = {"BEGIN": 2, "ROW": 2, "COUNT": 1, "COUNTRY": 1, "NAVAL": 2,
          "RESEARCH": 3, "END": 1}


def _date(s):
    match = _DATE.fullmatch(s) or _DATE_ZH.fullmatch(s)
    if not match:
        raise MeasurementError("invalid game date")
    year, month, day = map(int, match.groups())
    if not year or not 1 <= month <= 12 or not 1 <= day <= 30:
        raise MeasurementError("invalid game date")
    return f"{year:04d}.{month:02d}.{day:02d}"


def _integer(s, *, signed=False, optional=False):
    if optional and s == "?":
        return None
    if not _INTEGER.fullmatch(s):
        raise MeasurementError("expected an unabbreviated integral telemetry value")
    n = int(s.partition(".")[0])
    if not signed and n < 0:
        raise MeasurementError("unexpected negative telemetry value")
    return n


def _number(value, *, signed=False, optional=False):
    if optional and value == "?":
        return None
    if not _NUMBER.fullmatch(value):
        raise MeasurementError("invalid raw engine number")
    number = Decimal(value)
    if not signed and number < 0:
        raise MeasurementError("negative power")
    return number


def _units(value):
    if value is None:
        return None
    return int(value) if value == int(value) else float(value)


def _finish(tag, date, rows, parts):
    if _date(parts["END"][0]) != date:
        raise MeasurementError("measurement crossed a game date")
    if _integer(parts["COUNT"][0]) != len(rows):
        raise MeasurementError("fleet count mismatch")
    total = sum(rows, Decimal(0))
    extra = {"country_power": _units(_number(parts["COUNTRY"][0], optional=True)),
             "naval_used": _integer(parts["NAVAL"][0], optional=True),
             "naval_cap": _integer(parts["NAVAL"][1], optional=True)}
    if rows and not total and extra["country_power"]:
        raise MeasurementError("all mobile readings zero despite positive country power")
    for i, name in enumerate(_BRANCHES):
        extra[name] = _units(_number(parts["RESEARCH"][i], signed=True, optional=True))
    panel = [int(value.to_integral_value(rounding=ROUND_HALF_UP)) for value in rows]
    return {
        "tag": tag, "date": date, "count": len(rows),
        "powers": [_units(x) for x in rows], "total": _units(total),
        "row_sum": _units(total), "estimated": False,
        "panel_powers": panel, "panel_total": sum(panel), "panel_estimated": True,
        "unknown": [key for key, value in extra.items() if value is None],
        **extra,
    }


def parse_series(log_text: str, tag: str = "checkpoint") -> list[dict]:
    """Read time-ordered samples for one run. Reject incomplete or repeated days."""
    marker = f"{_PREFIX}|{_tag(tag)}|"
    if not isinstance(log_text, str):
        raise MeasurementError("decoded game log text required")
    series = []
    date = None
    for line in log_text.lstrip("\ufeff").splitlines():
        if marker not in line:
            continue
        prefix, _, payload = line.partition(marker)
        if len(prefix) > 768 or len(payload) > 512 or not _LOG_PREFIX.fullmatch(prefix.strip()):
            raise MeasurementError("unexpected telemetry log framing")
        kind, *fields = payload.strip().split("|")
        if len(fields) != _SIZES.get(kind):
            raise MeasurementError("invalid telemetry record")
        observed = _LOG_DATE.search(prefix)
        if observed and _date(observed[1]) != (_date(fields[0]) if kind == "BEGIN" else date):
            raise MeasurementError("engine and payload dates disagree")
        if kind == "BEGIN":
            if fields[1] != "2":
                raise MeasurementError("unknown probe format")
            if date is not None:
                raise MeasurementError("overlapping fleet measurements")
            date = _date(fields[0])
            if series and date <= series[-1]["date"]:
                raise MeasurementError("duplicate or out-of-order measurement")
            rows = []
            parts = {}
        elif date is None:
            raise MeasurementError("fleet measurement missing its beginning")
        elif kind == "ROW":
            if parts or _integer(fields[0]) != len(rows) + 1:
                raise MeasurementError("duplicate, missing or unordered fleet row")
            rows.append(_number(fields[1]))
        elif kind != _ORDER[len(parts)]:
            raise MeasurementError("duplicate, missing or unordered summary record")
        else:
            parts[kind] = fields
            if kind == "END":
                series.append(_finish(tag, date, rows, parts))
                date = None
    if date is not None:
        raise MeasurementError("incomplete fleet measurement")
    return series


def parse_measurement(log_text: str, tag: str = "checkpoint") -> dict:
    """Require exactly one complete measurement for the requested tag."""
    records = parse_series(log_text, tag)
    if len(records) != 1:
        raise MeasurementError("expected exactly one fleet measurement")
    return records[0]
