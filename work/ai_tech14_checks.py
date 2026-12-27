"""Local-only checks for the experimental AI overlay. Never launch Stellaris."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import tempfile
from unittest.mock import patch

if __package__:
    from . import ai_tech14 as policy
else:
    import ai_tech14 as policy


def _require(condition, message):
    if not condition:
        raise AssertionError(message)


def _normalized(text):
    return re.sub(rb'#[^\r\n]*|"(?:\\.|[^"\\])*"',
                  lambda m: b" " * len(m[0]), text)


def _closing(mask, start):
    depth = 1
    for m in re.finditer(rb"[{}]", mask[start:]):
        depth += 1 if m[0] == b"{" else -1
        if not depth:
            return start + m.start()
    raise AssertionError("unclosed block")


def _check_independent(source, result, keys):
    """Compare every unmodified byte and independently inspect the insertion."""
    a, b = _normalized(source), _normalized(result)
    pos_a = pos_b = 0
    # Extract the direct ai_weight body by depth counting, independently of
    # the generator's assignment token stack and byte-splice reversal.
    def end(mask, name):
        key = re.search(rb"(?m)^[ \t]*" + name.encode() + rb"\s*=\s*\{", mask)
        _require(key is not None, "missing technology")
        last = _closing(mask, key.end())
        ai = re.search(rb"\bai_weight\s*=\s*\{", mask[key.end():last])
        _require(ai is not None, "missing ai_weight")
        prefix = mask[key.end():key.end()+ai.start()]
        _require(prefix.count(b"{") == prefix.count(b"}"), "nested ai_weight")
        return _closing(mask, key.end()+ai.end())

    for ca, name in sorted((end(a, k), k) for k in keys):
        cb = end(b, name)
        n = ca - pos_a
        _require(n >= 0 and result[pos_b:pos_b+n] == source[pos_a:ca],
                 "modified original technology fields")
        inserted = result[pos_b+n:cb]
        text = " ".join(inserted.decode("ascii").split())
        factor, conditions = policy.POLICY[name]
        _require(1 < factor <= 10, "unexpected multiplier")
        expected = " ".join(("modifier = {", "factor = "+str(factor),
                             "is_multiplayer = no", "is_country_type = default",
                             "has_country_flag = sstlab_policy", *conditions, "}"))
        _require(text == expected, "missing subject gate or unexpected text")
        for item in conditions:
            _require(re.fullmatch(r"(?:years_passed [<>] \d+|country_uses_bio_ships = (?:yes|no)"
                                  r"|has_technology = tech_\w+|has_origin = origin_\w+)", item),
                     "unexpected game effect")
        pos_a, pos_b = ca, cb
    _require(source[pos_a:] == result[pos_b:], "modified tail")
    _require(result.count(b"sstlab_policy") == len(keys), "extra experimental flags")


def _reject(kind, op):
    try:
        op()
    except kind:
        return
    raise AssertionError("expected "+kind.__name__)


def verify_ai_tech14(game: Path = Path("D:/steam/steamapps/common/Stellaris")) -> int:
    """Use only a fresh isolated output tree. Returns the count of tech checks."""
    game = Path(game).resolve(strict=True)
    tmp = Path(__file__).resolve().parent / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ai-tech14-", dir=tmp) as own:
        root = Path(own).resolve(strict=True)
        _require(root.parent == tmp.resolve() and root.name.startswith("ai-tech14-"),
                 "invalid test root")
        mod = root/"experiment"
        _reject(ValueError, lambda: policy.build_tech_policy(game, game/"common"))
        result = policy.build_tech_policy(game, mod)
        _require(result["round_trip"] and not result["gameplay_verified"], "status")
        _require(result["file_count"] == 7 and result["count"] == 61, "coverage drift")
        _require(policy.verify_tech_policy(game, mod) == result, "verify mismatch")
        _require(policy.build_tech_policy(game, mod) == result, "idempotence")
        seen = set()
        for rel, record in result["files"].items():
            before, after = (game/rel).read_bytes(), (mod/rel).read_bytes()
            _require(record["before_sha256"] == sha256(before).hexdigest(), "source changed")
            _require(record["after_sha256"] == sha256(after).hexdigest(), "output changed")
            _check_independent(before, after, record["keys"])
            _require(not seen.intersection(record["keys"]), "duplicate selection")
            seen.update(record["keys"])
        _require(seen == policy.POLICY.keys(), "missing policy targets")
        _require({f.relative_to(mod).as_posix() for f in mod.rglob("*") if f.is_file()} ==
                 set(result["files"]), "unexpected extra files")

        # Only mutate our disposable copy. Both subtle and obvious edits must fail.
        rel = "common/technology/00_eng_tech.txt"
        target = mod/rel
        before, generated = (game/rel).read_bytes(), target.read_bytes()
        for old, new in [(b"is_multiplayer = no", b"is_ai = yes"),
                         (b"has_country_flag = sstlab_policy", b"always = yes"),
                         (b"weight_modifier", b"weight_mismatch"),
                         (b"prerequisites", b"requirements")]:
            mutated = generated.replace(old, new, 1)
            _require(mutated != generated, "invalid negative fixture")
            target.write_bytes(mutated)
            _reject(FileExistsError, lambda: policy.verify_tech_policy(game, mod))
            _reject(AssertionError, lambda: _check_independent(before, mutated, result["files"][rel]["keys"]))
            _require(target.read_bytes() == mutated, "unexpected overwrite")
        target.write_bytes(generated)
        _require(policy.verify_tech_policy(game, mod) == result, "restoration failed")

        # A collision in the last file must not partially populate a fresh tree.
        other = root/"conflict"
        last = other/sorted(result["files"])[-1]
        last.parent.mkdir(parents=True)
        last.write_bytes(b"existing")
        _reject(FileExistsError, lambda: policy.build_tech_policy(game, other))
        _require(list(other.rglob("*.txt")) == [last] and last.read_bytes() == b"existing",
                 "non-atomic preflight")
        original_open = Path.open
        partial = root/"interrupted"
        def failing_open(path, mode="r", *args, **kwargs):
            if mode == "xb" and path.name == last.name:
                raise OSError("simulated output interruption")
            return original_open(path, mode, *args, **kwargs)
        with patch.object(Path, "open", failing_open):
            _reject(OSError, lambda: policy.build_tech_policy(game, partial))
        _require(not list(partial.rglob("*.txt")), "partial files left behind")

        # Braces inside comments or strings and a nested lookalike must not count.
        mock = (b'tech_cruisers = {\r\n # ai_weight = { bogus\r\n'
                b' attr = "{ # }" nested = { ai_weight = { } }\r\n ai_weight = { }\r\n}')
        locations = policy._locations(mock)["tech_cruisers"]
        _require(len(locations) == 1 and locations[0] == mock.rindex(b"}\r\n}"),
                 "wrong nested AI block selected")
        overlay = policy._overlay(mock, [(locations[0], "tech_cruisers")])
        _require(policy._restore(overlay) == mock, "CRLF restoration")
        _reject(ValueError, lambda: policy._locations(mock[:-1]))
        _reject(ValueError, lambda: policy._locations(mock+mock))
        _require(len(policy._locations(b"tech_cruisers = { ai_weight = {} ai_weight = {} }")
                     ["tech_cruisers"]) == 2, "ambiguous block undetected")
    _require(not root.exists(), "temporary overlay still present")
    return len(seen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", type=Path, default=Path("D:/steam/steamapps/common/Stellaris"))
    args = parser.parse_args()
    print("Verified AI research overlays for", verify_ai_tech14(args.game), "technologies")
