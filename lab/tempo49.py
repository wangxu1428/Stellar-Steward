"""Build and check Stellar Tempo. No engine files or player settings are changed."""
from pathlib import Path
import argparse
import hashlib
import itertools
import json
import re
import zipfile

from .verify49 import inspect_mod


SLUG = 'stellar_tempo'
VERSION = '0.1.0'
LABEL = '群星 · 轻量结算 | Stellar Tempo'
REVIEWED = '90596d8c2db9da0a8f75246581f99abec0190776100902283a8265f299958503'

FILES = {
    "rules": "game_rules/00_rules.txt",
    "species": "scripted_triggers/05_scripted_triggers_traits.txt",
    "country": "scripted_triggers/08_scripted_triggers_shroud.txt",
}
HELPERS = {
    "country": ("is_psionic", "has_adopted_psionic_tradition"),
    "species": ("has_psionic_species_trait", "is_latent_psionic_species", "is_psionic_species"),
}
RULES = ("is_country_psionic", "is_psionic_species", "species_has_uncapped_habitability_on_planet")


def _block(text, key):
    text = re.sub(r'#.*', '', text)
    heads = list(re.finditer(r'(?m)^' + re.escape(key) + r'\s*=\s*\{', text))
    if len(heads) != 1:
        raise ValueError(f"expected exactly one declaration of {key}")
    start = heads[0].end()
    depth = 1
    for i in range(start, len(text)):
        depth += (text[i] == "{") - (text[i] == "}")
        if not depth:
            return text[start:i]
    raise ValueError(f"unclosed declaration of {key}")


def _load_sources(game):
    if "v4.6.2 (9281)" not in (game/"launcher-settings.json").read_text(encoding="utf-8-sig"):
        raise ValueError("the reviewed build is Stellaris 4.6.2 (9281)")
    sources = {}
    for key, source in FILES.items():
        text = (game/"common"/source).read_text(encoding="utf-8-sig")
        sources[key] = {n: " ".join(_block(text, n).split())
                        for n in (RULES if key == "rules" else HELPERS[key])}
    return sources


def fingerprint(sources):
    return hashlib.sha256(json.dumps(sources, sort_keys=True).encode("utf8")).hexdigest()


def _parse(body):
    """Parse only the pure predicate subset used here. Reject any new syntax."""
    tokens = iter(re.findall(r"[{}=]|[^\s{}=]+", body))

    def group():
        terms = []
        for name in tokens:
            if name == "}":
                return terms
            if not re.fullmatch(r"\w+\??", name) or next(tokens) != "=":
                raise ValueError("unexpected predicate")
            value = next(tokens)
            if value == "{":
                terms.append((name, group()))
            elif re.fullmatch(r"\w+", value):
                terms.append((name, value))
            else:
                raise ValueError("unsupported predicate value")
        raise ValueError("unclosed predicate")

    try:
        result = group() if next(tokens) == "{" else None
        if not result or next(tokens, None) is not None:
            raise ValueError("extra, missing or empty clause")
        return result
    except StopIteration as exc:
        raise ValueError("truncated predicate") from exc


def _tree(terms, helpers, scope="self", any_of=False, seen=()):
    # Atom identity includes scope. Keep the presence test of the main species
    # explicit. Other scoped leaves have one test each, including optional FROM.
    out = []
    for key, body in terms:
        if isinstance(body, list):
            if key in {"AND", "OR"}:
                out.append(_tree(body, helpers, scope, key == "OR", seen))
            elif key in {"owner_main_species", "root", "from?"}:
                inner = _tree(body, helpers, scope + "." + key, False, seen)
                if key == "owner_main_species":
                    inner = ("all", (scope + ".has_main_species", inner))
                out.append(inner)
            else:
                raise ValueError(f"unknown scope {key}")
        elif key in helpers:
            if body != "yes" or key in seen:
                raise ValueError("unsupported helper call")
            out.append(_tree(helpers[key], helpers, scope, False, seen + (key,)))
        else:
            out.append(f"{scope}:{key}={body}")
    if not out:
        raise ValueError("empty group")
    return ("any" if any_of else "all", tuple(out))


def _atoms(node):
    if isinstance(node, str):
        return {node}
    return set().union(*map(_atoms, node[1]))


def _evaluate(node, active):
    if isinstance(node, str):
        return node in active
    op = all if node[0] == "all" else any
    return op(_evaluate(c, active) for c in node[1])


def compare(original, replacement, helpers):
    left = _tree(_parse("{" + original + "}"), helpers)
    right = _tree(_parse("{" + replacement + "}"), {})
    atoms = sorted(_atoms(left))
    if set(atoms) != _atoms(right) or len(atoms) > 14:
        raise ValueError("changed predicate or scope set")
    for states in itertools.product((False, True), repeat=len(atoms)):
        active = {name for name, flag in zip(atoms, states) if flag}
        if _evaluate(left, active) != _evaluate(right, active):
            raise ValueError("predicate outputs disagree")
    return 2**len(atoms)


def verify(game, text):
    sources = _load_sources(game)
    if fingerprint(sources) != REVIEWED:
        raise ValueError("rule inputs changed, review this game version")
    helpers = {n: _parse("{" + s + "}") for group in HELPERS for n, s in sources[group].items()}
    parsed = _parse("{" + re.sub(r"#.*", "", text) + "}")
    if tuple(k for k, _ in parsed) != RULES:
        raise ValueError("unexpected rule set")
    return {k: compare(sources["rules"][k], _block(text, k), helpers) for k in RULES}


def build(game, target):
    folder = Path(__file__).resolve().parents[1]/"work"/SLUG
    rules = (folder/"rules.txt").read_text(encoding="utf-8")
    truth = verify(game, rules)
    # Keep the version bound tight. The meaning of any of these predicates may change.
    desc = (f'version="{VERSION}"\nname="{LABEL}"\nsupported_version="4.6.2"\n'
            'tags={ "Utilities" }\n')
    files = {
        SLUG+".mod": desc + f'path="mod/{SLUG}"\n',
        SLUG+"/descriptor.mod": desc,
        SLUG+"/common/game_rules/zz_stellar_tempo.txt": rules,
        SLUG+"/使用说明.md": (folder/"使用说明.md").read_text(encoding="utf-8"),
    }
    target.parent.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for name, text in sorted(files.items()):
            z.writestr(zipfile.ZipInfo(name), text.encode("utf-8"),
                       compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    meta = inspect_mod(target, SLUG, VERSION)
    meta["assignments"] = truth
    return meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("game", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.game, args.target), ensure_ascii=False))
