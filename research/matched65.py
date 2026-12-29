"""Pair and summarize matched arm rows."""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

_REQUIRED = {"seed", "seat", "arm", "iron", "win", "score"}


def paired(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Pair rows by (seed, seat) and summarize iron versus other results."""
    if not isinstance(rows, list):
        raise ValueError("rows must be a list")
    groups: dict[tuple[Hashable, Hashable], list[dict[str, Any]]] = {}
    for row in rows:
        if not isinstance(row, dict) or not _REQUIRED.issubset(row):
            raise ValueError("invalid row")
        iron = row["iron"]
        win = row["win"]
        arm = row["arm"]
        score = row["score"]
        if type(arm) is not int or arm not in (0, 1):
            raise ValueError("invalid arm")
        if type(iron) is not bool or type(win) is not bool:
            raise ValueError("invalid boolean")
        if type(score) is not int or score < 0:
            raise ValueError("invalid score")
        seed, seat = row["seed"], row["seat"]
        try:
            hash((seed, seat))
        except (TypeError, ValueError):
            raise ValueError("unhashable seed or seat") from None
        key = (seed, seat)
        groups.setdefault(key, []).append(row)
    result = {"n": 0, "iron_wins": 0, "other_wins": 0, "gain": 0, "loss": 0, "delta": 0}
    for pair in groups.values():
        if len(pair) != 2:
            raise ValueError("duplicate or missing endpoint")
        if pair[0]["arm"] == pair[1]["arm"] or pair[0]["iron"] == pair[1]["iron"]:
            raise ValueError("invalid pair markers")
        iron_row = pair[0] if pair[0]["iron"] else pair[1]
        other_row = pair[1] if pair[0]["iron"] else pair[0]
        result["n"] += 1
        result["iron_wins"] += int(iron_row["win"])
        result["other_wins"] += int(other_row["win"])
        if iron_row["win"] and not other_row["win"]:
            result["gain"] += 1
        elif other_row["win"] and not iron_row["win"]:
            result["loss"] += 1
        result["delta"] += iron_row["score"] - other_row["score"]
    return result
