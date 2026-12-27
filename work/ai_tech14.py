"""Generate a private, disposable 4.6.2 AI research preference experiment.

Use a separate local-only mod directory. Never ship the generated overlays.
No country is marked here. Only the lab controller may mark its subject.
A technology must still be available through normal game mechanics.
"""
from hashlib import sha256
import json
from pathlib import Path
import re

_FLAG = "sstlab_policy"
# AI control of a human slot can still report is_ai = no. The flag must
# be assigned to the one lab subject by its single-player controller.
_GUARDS = ("is_multiplayer = no", "is_country_type = default", "has_country_flag = "+_FLAG)
_BIO = "country_uses_bio_ships = yes"
_NORMAL = "country_uses_bio_ships = no"
_EARLY = "years_passed < 25"
_LATE = "years_passed > 39"
# Positive multipliers for offered technologies only. No zeros, additions,
# negative weights or forced projects. Preserve every vanilla multiplier.
_RULES = (
    (4, (_EARLY,), "administrative_ai self_aware_logic"),
    (2, (_EARLY,), "physics_1 engineering_1 society_1 mining_1 power_plant_2 "
                    "planetary_unification colonial_centralization"),
    (2, (), "alloys_1 alloys_2 starbase_3 starbase_4"),
    (3, (), "doctrine_navy_size_1 doctrine_navy_size_2 doctrine_navy_size_3"),
    (3, (), "combat_computers_1 combat_computers_2 fusion_power cold_fusion_power "
            "antimatter_power shields_2 shields_3"),
    (2, (), "afterburners_1 sensors_2 sensors_3 thrusters_2 thrusters_3 hyper_drive_2"),
    (3, (_NORMAL,), "ship_armor_2 ship_armor_3"),
    (7, (_NORMAL,), "destroyers"),
    (10, (_NORMAL,), "cruisers"),
    (5, (_NORMAL,), "cruiser_build_speed missiles_2"),
    (5, (), "swarmer_missiles_1"),
    (3, (_NORMAL,), "lasers_2 disruptors_1"),
    (5, (_NORMAL,), "disruptors_2 disruptors_3"),
    (2, (_NORMAL, "has_technology = tech_disruptors_1"), "rare_crystals mine_rare_crystals"),
    (2, ("has_technology = tech_swarmer_missiles_1",), "volatile_motes mine_volatile_motes"),
    (4, (_LATE,), "swarmer_missiles_2 shields_4 doctrine_navy_size_4"),
    (3, (_NORMAL, _LATE), "battleships"),
    (7, (_NORMAL, "has_technology = tech_battleships"), "arc_emitter_1 arc_emitter_2"),
    (3, (_BIO,), "eco_simulation food_processing_1"),
    (7, (_BIO,), "strike_craft_1 strike_craft_2 strike_craft_3"),
    (10, (_BIO,), "harbingers"),
    (5, (_BIO,), "harbinger_build_speed"),
    (3, (_BIO,), "harbinger_growth_1 harbinger_growth_2"),
    (2, (_BIO, _LATE), "stingers"),
    (5, ("has_origin = origin_shroudwalker_apprentice", _EARLY), "psionic_theory"),
)
POLICY = {"tech_"+name: (factor, conditions)
          for factor, conditions, names in _RULES for name in names.split()}
if len(POLICY) != sum(len(x[2].split()) for x in _RULES):
    raise ValueError("duplicate research policy")


def _locations(source):
    """Byte offsets at the closing braces of direct ai_weight blocks."""
    tokens = re.compile(rb'#[^\r\n]*|"(?:\\.|[^"\\])*"|(\w+)\s*=\s*\{|[{}]')
    stack, found = [], {}
    for m in tokens.finditer(source):
        if m[0][:1] in (b"#", b'"'):
            continue
        if m[0] == b"}":
            if not stack:
                raise ValueError("unexpected closing brace")
            if len(stack) == 2 and stack[1] == "ai_weight":
                found[stack[0]].append(m.start())
            stack.pop()
        else:
            name = m[1].decode("ascii") if m[1] else ""
            if not stack and name.startswith("tech_"):
                if name in found:
                    raise ValueError("duplicate technology: "+name)
                found[name] = []
            elif not stack:
                found.setdefault(name, [])
            stack.append(name)
    if stack:
        raise ValueError("unclosed technology block")
    return found


def _modifier(name, newline):
    factor, conditions = POLICY[name]
    body = ("factor = "+str(factor),) + _GUARDS + conditions
    text = ["", "\t\tmodifier = {", *("\t\t\t"+field for field in body),
            "\t\t}", "\t"]
    return newline.join(s.encode("ascii") for s in text)


def _overlay(original, positions):
    """Only insert bytes. Confirm every inserted span stays at depth two."""
    nl = b"\r\n" if b"\r\n" in original else b"\n"
    generated = bytearray()
    end = 0
    for pos, name in sorted(positions):
        generated.extend(original[end:pos])
        generated.extend(_modifier(name, nl))
        end = pos
    generated.extend(original[end:])
    return bytes(generated)


def _restore(overlay):
    """Verify placement and guards on every generated block, then undo them."""
    result = bytearray(overlay)
    locations = _locations(overlay)
    spans = []
    nl = b"\r\n" if b"\r\n" in overlay else b"\n"
    for name in POLICY.keys() & locations.keys():
        if len(locations[name]) != 1:
            raise ValueError("unexpected ai_weight count: "+name)
        pos = locations[name][0]
        block = _modifier(name, nl)
        if overlay[pos-len(block):pos] != block:
            raise ValueError("unexpected research modifier: "+name)
        spans.append((pos-len(block), pos))
    for start, end in sorted(spans, reverse=True):
        del result[start:end]
    return bytes(result)


def _plan(game, modroot):
    game = Path(game).resolve(strict=True)
    root = Path(modroot).resolve()
    if root.is_relative_to(game) or game.is_relative_to(root):
        raise ValueError("use a separate private mod directory")
    destination = root / "common" / "technology"
    if destination.resolve() != destination:
        raise ValueError("linked output directory")
    info = json.loads((game/"launcher-settings.json").read_text(encoding="utf-8-sig"))
    if info.get("rawVersion") != "v4.6.2":
        raise ValueError("recheck local tech rules before using another game version")
    touched, present = [], set()
    for source in sorted((game/"common"/"technology").glob("*.txt")):
        original = source.read_bytes()
        locations = _locations(original)
        names = sorted(POLICY.keys() & locations.keys())
        if not names:
            continue
        if _FLAG.encode() in original:
            raise ValueError("source already contains the experimental flag")
        if present.intersection(names):
            raise ValueError("duplicate technology across files")
        present.update(names)
        offsets = []
        for name in names:
            if len(locations[name]) != 1:
                raise ValueError("expected one existing ai_weight for "+name)
            offsets.append((locations[name][0], name))
        overlay = _overlay(original, offsets)
        if _restore(overlay) != original:
            raise ValueError("non-reversible transformation")
        target = destination/source.name
        if target.resolve() != target:
            raise ValueError("linked output file")
        if target.exists() and target.read_bytes() != overlay:
            raise FileExistsError("conflicting private overlay: "+source.name)
        touched.append((target, overlay, original, names))
    missing = POLICY.keys()-present
    if missing:
        raise ValueError("missing technologies: "+", ".join(sorted(missing)))
    return touched


def _report(items):
    files = {}
    for path, expected, original, names in items:
        actual = path.read_bytes()
        if actual != expected or _restore(actual) != original:
            raise ValueError("AI policy does not round-trip: "+path.name)
        files["common/technology/"+path.name] = dict(
            keys=names, before_sha256=sha256(original).hexdigest(),
            after_sha256=sha256(actual).hexdigest())
    return dict(version="4.6.2", flag=_FLAG, guards=list(_GUARDS),
                count=sum(len(v["keys"]) for v in files.values()),
                file_count=len(files), files=files, round_trip=True,
                scope="existing_ai_weight_only", gameplay_verified=False)


def verify_tech_policy(game: Path, modroot: Path) -> dict:
    """Read-only. Check exact bytes against the installation and policy."""
    return _report(_plan(game, modroot))


def build_tech_policy(game: Path, modroot: Path) -> dict:
    """Generate same-path overlays locally. Never modify an existing file."""
    plan = _plan(game, modroot)
    created = []
    try:
        for target, overlay, _, _ in plan:
            if target.exists():
                continue
            target.parent.mkdir(exist_ok=True, parents=True)
            with target.open("xb") as fh:
                created.append(target)
                fh.write(overlay)
        return _report(plan)
    except BaseException:
        for target in reversed(created):
            target.unlink(missing_ok=True)
        raise
