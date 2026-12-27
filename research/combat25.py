"""Static Contingency screening for Stellaris 4.6.2, using local base-game files.

No game process, saves, third-party packages or account access. This is a
deterministic continuous-fire comparison, not the game's combat simulator.
One clock unit uses the raw weapon table time scale, never calendar days.
Layer and damage factors are explicit scenario inputs, not the crisis slider.
"""
import argparse
import csv
import json
import math
import os
import re
from collections import Counter
from pathlib import Path

LAYERS = ("shield", "armor", "hull")
KINDS = ("large", "small")
LOADOUTS = {"disruptor2": "MEDIUM_DISRUPTOR_2", "disruptor3": "MEDIUM_DISRUPTOR_3",
            "swarmer1": "SWARMER_MISSILE_1", "swarmer2": "SWARMER_MISSILE_2"}
SECTIONS = ("CRUISER_BOW_M2", "CRUISER_MID_M3", "CRUISER_STERN_M1")
WEAPON_FIELDS = ("power", "min_damage", "max_damage", "min_windup", "max_windup",
                 "cooldown", "range", "accuracy", "tracking", "shield_penetration",
                 "armor_penetration", "shield_damage", "armor_damage", "hull_damage",
                 "size_damage_factor")


def default_game():
    """Use --game or STELLARIS_ROOT for other Steam libraries."""
    return Path(os.environ.get("STELLARIS_ROOT", "D:/steam/steamapps/common/Stellaris"))


def _read(path):
    return re.sub(r"#.*", "", path.read_text(encoding="utf-8-sig"))


def _defs(text):
    return {k: float(v) for k, v in re.findall(
        r"(?m)^(@\w+)\s*=\s*(-?[\d.]+)\s*$", text)}


def _number(text, field, symbols, default=None):
    m = re.search(r"(?m)^[ \t]*"+re.escape(field)+r"\s*=\s*([@\w.-]+)", text)
    if not m:
        if default is None:
            raise ValueError(f"missing numeric field {field}")
        return default
    v = m[1]
    return symbols[v] if v.startswith("@") else float(v)


def _blocks(text):
    # Restricted to the unindented top-level records in the named source files.
    return re.findall(r"(?ms)^(\w+)[ \t]*=[ \t]*\{(.*?)^}", text)


def _record(text, name):
    return next(b for k, b in _blocks(text) if k == name)


def _cost(body, symbols):
    m = re.search(r"\bcost\s*=\s*\{([^{}]*)}", body)
    if not m:
        raise ValueError("missing flat cost")
    return {k: symbols[v] if v.startswith("@") else float(v)
            for k, v in re.findall(r"(\w+)\s*=\s*([@\w.-]+)", m[1])}


def _fleet_counts(effects, name):
    block = _record(effects, name)
    pairs = re.findall(r'while\s*=\s*\{\s*count\s*=\s*(\d+)\s*create_ship\s*=\s*\{'
                       r'[^{}]*?design\s*=\s*"NAME_(Euthanizer|Sterilizer)"', block)
    if len(pairs) != 2:
        raise ValueError(f"review {name} in scripted effects")
    d = {kind: int(n) for n, kind in pairs}
    return (d["Euthanizer"], d["Sterilizer"])


def load(game=None):
    """Read a narrow set of vanilla definitions. Reject unsupported changes."""
    root = Path(game) if game else default_game()
    common = root / "common"
    ct = common / "component_templates"
    symbols = {}
    for name in ("02_scripted_variables_component_cost", "03_scripted_variables_ships"):
        symbols.update(_defs(_read(common / "scripted_variables" / (name+".txt"))))
    components = {}
    for stem in ("utilities", "utilities_roles", "utilities_sensors", "utilities_thrusters",
                 "utilities_drives", "utilities_reactors", "utilities_shields",
                 "utilities_afterburners", "weapons_energy", "weapons_missiles",
                 "weapons_extra_large"):
        text = _read(ct / ("00_"+stem+".txt"))
        env = dict(symbols, **_defs(text))
        for _, body in _blocks(text):
            m = re.search(r'\bkey\s*=\s*"(\w+)"', body)
            if m:
                components[m[1]] = (body, env)

    def prop(k, name, default=0):
        body, env = components[k]
        return _number(body, name, env, default)

    with (ct / "weapon_components.csv").open(encoding="utf-8-sig") as fh:
        rows = csv.DictReader((s for s in fh if s.strip() and not s.startswith("#")),
                              delimiter=";")
        weapons = {}
        for row in rows:
            key = row["key"]
            if key in components:
                weapons[key] = {f: float(row[f]) for f in WEAPON_FIELDS}
                weapons[key]["min_range"] = prop(key, "min_range")
                weapons[key]["missile"] = bool(re.search(
                    r"(?m)^\s*type\s*=\s*missile\b", components[key][0]))

    def frame(ship, equipment):
        def total(field):
            return sum(n * prop(k, field) for k, n in equipment.items())
        evasion = (_number(ship, "ship_evasion_add", symbols) + total("ship_evasion_add"))
        return dict(hp=(total("ship_shield_add"), total("ship_armor_add"),
                        _number(ship, "max_hitpoints", symbols)),
                    hardening=(total("ship_shield_hardening_add"),
                               total("ship_armor_hardening_add")),
                    evasion=evasion * (1 + total("ship_evasion_mult")) / 100,
                    accuracy=total("ship_accuracy_add") / 100,
                    tracking=total("ship_tracking_add") / 100,
                    fire_rate=1 + total("ship_fire_rate_mult"),
                    range_factor=1 + total("ship_weapon_range_mult"))

    enemy_sizes = _read(common / "ship_sizes/10_ai_ships.txt")
    enemy_designs = _blocks(_read(common / "global_ship_designs/ai_ship_designs.txt"))
    targets = {}
    for kind, key in zip(KINDS, ("Euthanizer", "Sterilizer")):
        body = next(b for _, b in enemy_designs if f'"NAME_{key}"' in b)
        ship = _record(enemy_sizes, kind+"_ship_ai")
        if not re.search(r'ship_size\s*=\s*'+kind+'_ship_ai', body):
            raise ValueError("unexpected crisis ship size")
        keys = re.findall(r'(?:template|required_component)\s*=\s*"(\w+)"', body)
        # The first template is a section. Point defence is represented by
        # the sensitivity on missile survival, not by direct ship damage.
        excluded = {"POINT_DEFENCE_2", "AUTO_REPAIR"}
        items = Counter(k for k in keys[1:] if k not in excluded)
        guns = {k: n for k, n in items.items() if k in weapons}
        if sum(guns.values()) != (6 if kind == "large" else 4):
            raise ValueError("review crisis weapons")
        targets[kind] = dict(frame(ship, items), guns=guns)

    effects = _read(common / "scripted_effects/00_scripted_effects.txt")
    roaming = _fleet_counts(effects, "create_ai_fleet")
    guard = _fleet_counts(effects, "create_ai_planet_defense")
    crisis = _read(root / "events/crisis_events_3.txt")
    first_hub = crisis.split('set_name = "NAME_Sterilization_Hub_1"', 1)[1].split(
        "random_country", 1)[0]
    calls = len(re.findall(r"\bcreate_ai_fleet\s*=\s*yes", first_hub))
    if calls != 2 or first_hub.count("create_ai_planet_defense") != 1:
        raise ValueError("review first hub deployment")
    formations = dict(roaming=roaming, guard=guard,
                      combined=tuple(g+calls*r for g, r in zip(guard, roaming)))

    hull = _record(_read(common / "ship_sizes/00_ship_sizes.txt"), "cruiser")
    sections = _read(common / "section_templates/cruiser.txt")
    parts = [b for _, b in _blocks(sections) if any('"'+k+'"' in b for k in SECTIONS)]
    slots = sum(b.count('"medium_turret"') for b in parts)
    utility = sum(_number(b, "medium_utility_slots", {}, 0) for b in parts)
    if len(parts) != 3 or slots != 6 or utility != 8:
        raise ValueError("review cruiser section slots")
    section_alloys = sum(_cost(b, _defs(sections))["alloys"] for b in parts)
    designs = {}
    for design, gun in LOADOUTS.items():
        cpu = "PICKET" if design.startswith("disruptor") else "ARTILLERY"
        kit = {gun: slots, "MEDIUM_SHIELD_3": 5, "MEDIUM_ARMOR_3": 3,
               "CRUISER_ANTIMATTER_REACTOR": 1, "CRUISER_SHIP_THRUSTER_3": 1,
               "HYPER_DRIVE_2": 1, "SENSOR_3": 1, "AFTERBURNER_1": 1,
               "COMBAT_COMPUTER_"+cpu+"_ADVANCED": 1}
        costs = Counter(alloys=section_alloys)
        power = 0
        techs = {"tech_cruisers"}
        for k, n in kit.items():
            body, env = components[k]
            for resource, amount in _cost(body, env).items():
                costs[resource] += n * amount
            power += n * (weapons[k]["power"] if k == gun else prop(k, "power", None))
            gate = re.search(r"prerequisites\s*=\s*\{([^{}]*)}", body)
            if gate:
                techs.update(re.findall(r"\btech_\w+", gate[1]))
        if power < 0:
            raise ValueError(f"negative power for {design}")
        designs[design] = dict(frame(hull, kit), guns={gun: slots}, equipment=kit,
                               direct_techs=sorted(techs), cost=dict(costs), power=power,
                               build_days=_number(hull, "base_buildtime", symbols),
                               command=_number(hull, "fleet_slot_size", symbols))
    used = set(LOADOUTS.values()).union(*(d["guns"] for d in targets.values()))
    return dict(weapons={k: weapons[k] for k in sorted(used)}, targets=targets,
                formations=formations, designs=designs)


def _clip(v):
    return min(1.0, max(0.0, v))


def _pass(p, hardening, rule):
    if rule == "subtract":
        return _clip(p - hardening)
    if rule == "multiply":
        return _clip(p * (1 - hardening))
    raise ValueError("unknown hardening model")


def layers(raw, shield_pass, armor_pass, factors, hp):
    """Allocate raw damage exactly once before per-layer damage multipliers."""
    s = shield_pass if hp[0] > 0 else 1.0
    a = armor_pass if hp[1] > 0 else 1.0
    return (raw*(1-s)*factors[0], raw*s*(1-a)*factors[1], raw*s*a*factors[2])


def drain(hp, streams):
    """Fluid limit with simultaneous penetration and exact phase boundaries.

    Streams are tuples of raw rate, shield pass, armor pass and three
    multipliers. No integer rounding or averaging of unlike penetration.
    """
    left = list(hp)
    elapsed = 0.0
    phases = []
    for _ in range(3):
        if left[2] <= 0:
            break
        rates = tuple(sum(v) for v in zip(*(layers(*src, left) for src in streams)))
        times = [pool/r if r > 0 and pool > 0 else math.inf
                 for pool, r in zip(left, rates)]
        duration = min(times, default=math.inf)
        if not math.isfinite(duration):
            return dict(work=None, remaining=tuple(left), phases=phases)
        phases.append(dict(duration=duration, rates=rates))
        elapsed += duration
        left = [0.0 if t == duration else max(0.0, pool-duration*r)
                for pool, r, t in zip(left, rates, times)]
    return dict(work=elapsed if left[2] <= 0 else None, remaining=tuple(left), phases=phases)


def screen(data, design="disruptor2", formation="roaming", *,
           layer_scale=(1, 1, 1), distance=None, missile_survival=1.0,
           hardening="subtract", extra_hardening=(0, 0), evasion_delta=0.0,
           damage_factor=1.0, enemy_damage_factor=1.0, windup=True,
           salvo_budget=None):
    """One fixed-distance screen. None distance ignores all range limits.

    layer_scale and enemy_damage_factor apply to the crisis only. These are
    explicit what-if inputs. No default crisis multiplier is inferred.
    salvo_budget is an optional measured number of effective full volleys
    per cruiser. Returns idealized workload, not survival or victory odds.
    """
    if len(layer_scale) != 3 or len(extra_hardening) != 2:
        raise ValueError("expected shield, armor, hull scales and two hardening deltas")
    values = (*layer_scale, *extra_hardening, evasion_delta, damage_factor,
              enemy_damage_factor, missile_survival)
    if (not all(math.isfinite(v) for v in values) or min(layer_scale) <= 0 or
            min(damage_factor, enemy_damage_factor) < 0 or not 0 <= missile_survival <= 1 or
            (distance is not None and (distance < 0 or not math.isfinite(distance))) or
            (salvo_budget is not None and (salvo_budget <= 0 or not math.isfinite(salvo_budget)))):
        raise ValueError("invalid scenario")
    player = data["designs"][design]
    counts = data["formations"][formation]
    guns = data["weapons"]
    incoming, incoming_info, outgoing = [], [], {}
    total = fire_clock = 0.0

    def stream(k, count, source, target, scale):
        gun = guns[k]
        active = distance is None or gun["min_range"] <= distance <= gun["range"]*source["range_factor"]
        tracking = gun["tracking"] + source["tracking"]
        hit = _clip(gun["accuracy"] + source["accuracy"] - max(0, target["evasion"]-tracking))
        s, a = [_pass(gun[r+"_penetration"], h, hardening)
                for r, h in zip(LAYERS[:2], target["hardening"])]
        factors = tuple(gun[r+"_damage"] for r in LAYERS)
        period = gun["cooldown"]
        if windup:
            period += (gun["min_windup"]+gun["max_windup"])/2
        cycle = period / source["fire_rate"]
        raw = count * (gun["min_damage"]+gun["max_damage"]) * 0.5 * hit * scale
        raw *= missile_survival if gun["missile"] else 1
        if not active:
            raw = 0.0
        return ((raw/cycle, s, a, factors),
                dict(weapon=k, count=count, in_range=active, hit=hit, raw_volley=raw,
                     penetration=(s, a), cycle=cycle,
                     initial_volley=layers(raw, s, a, factors, target["hp"])))

    for kind, n in zip(KINDS, counts):
        enemy = dict(data["targets"][kind])
        enemy["hp"] = tuple(v*f for v, f in zip(enemy["hp"], layer_scale))
        enemy["hardening"] = tuple(_clip(v+d) for v, d in zip(enemy["hardening"], extra_hardening))
        enemy["evasion"] = _clip(enemy["evasion"] + evasion_delta)
        k, mounts = next(iter(player["guns"].items()))
        src, info = stream(k, mounts, player, enemy, damage_factor)
        result = drain(enemy["hp"], [src])
        vol = result["work"]/info["cycle"] if result["work"] is not None else None
        outgoing[kind] = dict(info, **result, hp=enemy["hp"], targets=n, volleys_per_target=vol)
        if vol is None:
            total = fire_clock = None
        elif total is not None:
            total += vol*n
            fire_clock += result["work"]*n
        for weapon, amount in enemy["guns"].items():
            src, entry = stream(weapon, amount*n, enemy, player, enemy_damage_factor)
            incoming.append(src)
            incoming_info.append(dict(entry, source=kind))
    # The incoming fleet keeps all guns for the entire exposure. This is a
    # comparison of firepower, not a simultaneous attrition model.
    response = drain(player["hp"], incoming)
    return dict(design=design, formation=formation, enemy_counts=counts,
                assumptions=dict(layer_scale=layer_scale, distance=distance, hardening=hardening,
                                 extra_hardening=extra_hardening, evasion_delta=evasion_delta,
                                 missile_survival=missile_survival, windup=windup,
                                 damage_factor=damage_factor, enemy_damage_factor=enemy_damage_factor,
                                 salvo_budget=salvo_budget),
                outgoing=outgoing, equivalent_volleys=total, cruiser_clock=fire_clock,
                ideal_hulls=None if total is None or salvo_budget is None else math.ceil(total/salvo_budget),
                incoming=dict(response, weapons=incoming_info))


def report(data):
    """Compact sensitivity table. Distances are snapshots, not predicted paths."""
    variants = dict(open={}, near35=dict(distance=35), far100=dict(distance=100),
                    evasion20=dict(evasion_delta=.2), hardening10=dict(extra_hardening=(.1, .1)),
                    hardening_product=dict(hardening="multiply"),
                    missiles_half=dict(missile_survival=.5),
                    shields2=dict(layer_scale=(2, 1, 1)), armor2=dict(layer_scale=(1, 2, 1)),
                    hull2=dict(layer_scale=(1, 1, 2)), cooldown_only=dict(windup=False))
    rows = []
    for formation in data["formations"]:
        for design in data["designs"]:
            for tag, params in variants.items():
                y = screen(data, design, formation, **params)
                rows.append(dict(design=design, formation=formation, case=tag,
                                 volleys=y["equivalent_volleys"], cruiser_clock=y["cruiser_clock"],
                                 return_fire_clock=y["incoming"]["work"],
                                 hits=[t["hit"] for t in y["outgoing"].values()],
                                 penetration=y["outgoing"]["large"]["penetration"],
                                 salvos=[t["initial_volley"] for t in y["outgoing"].values()]))
    return dict(scope="static base templates, no crisis scaling, not a victory prediction",
                layers=LAYERS, formations=data["formations"], designs=data["designs"],
                targets=data["targets"], variants=variants, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, default=default_game())
    args = parser.parse_args()
    print(json.dumps(report(load(args.game)), allow_nan=False, separators=(",", ":")))
