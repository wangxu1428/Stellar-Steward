"""Single-entry cache for tech_race14.Catalog over a stable local installation.

Run python -B -m lab.assets23 --game PATH. The optional layers are ordered
(label, unpacked root) pairs, DLC first and mods last. The caller must resolve
the load order. Only whole-file shadowing at identical relative paths is modeled.
Archives, replace_path and in-game DLC eligibility are outside this experiment.
"""
import argparse
from copy import copy
from dataclasses import dataclass, field
from io import BytesIO, TextIOWrapper
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from research.tech_race14 import Catalog, DEFAULT_GAME


@dataclass(frozen=True, order=True)
class _File:
    path: Path
    data: bytes = field(compare=False)

    def read_text(self, *, encoding):
        with TextIOWrapper(BytesIO(self.data), encoding=encoding) as stream:
            return stream.read()


class _Common:
    """Serve the exact bytes used for the key, with native Path sort order."""
    def __init__(self, files, folder=Path()):
        self.files, self.folder = files, folder

    def __truediv__(self, name):
        path = self.folder / name
        if path.suffix:
            return _File(path, self.files[path])
        return _Common(self.files, path)

    def glob(self, pattern):
        if pattern != '*.txt':
            raise ValueError('Untracked catalog dependency')
        return (_File(p, v) for p, v in self.files.items() if p.parent == self.folder)


def _capture(game, version, dlc, mods):
    game = Path(game)
    if version is None:
        version = json.loads((game / 'launcher-settings.json').read_text(encoding='utf-8-sig'))['version']
    if not isinstance(version, str) or not version:
        raise ValueError('Missing game version')
    order, paths = [], {}
    for group, layers in [('base', [('vanilla', game)]), ('dlc', dlc), ('mod', mods)]:
        for label, root in layers:
            if not isinstance(label, str) or not label:
                raise ValueError('Invalid layer name')
            common = Path(root) / 'common'
            if not common.is_dir():
                raise FileNotFoundError('Expected an unpacked common directory')
            order.append((group, label, common))
            for folder in ('scripted_variables', 'technology'):
                for path in (common / folder).glob('*.txt'):
                    paths[path.relative_to(common)] = path
            for name in ('defines/00_defines.txt', 'technology/tier/00_tier.txt'):
                if (common / name).is_file():
                    paths[Path(name)] = common / name
    # Compare immutable bytes directly. Even a same-size edit with restored
    # timestamps invalidates the entry. The parser never reopens these paths.
    return version, tuple(order), {p: source.read_bytes() for p, source in paths.items()}


class CatalogCache:
    """Keep one parsed view. The mutable mappings belong to each reader."""
    def __init__(self):
        self._entry = None
        self.hits = 0
        self.builds = 0

    def read(self, game=DEFAULT_GAME, *, version=None, dlc=(), mods=()):
        key = _capture(game, version, dlc, mods)
        entry = self._entry
        if entry is None or entry[0] != key:
            catalog = Catalog(common=_Common(key[2]))
            self._entry = key, catalog
            self.builds += 1
        else:
            catalog = entry[1]
            self.hits += 1
        result = copy(catalog)
        # Tech entries are frozen dataclasses containing immutable fields.
        result.rows = catalog.rows.copy()
        result.threshold = catalog.threshold.copy()
        return result


def _fixture(root, options):
    """Only the two numeric defines used by Catalog, for controlled overlays."""
    path = Path(root) / 'common/defines/00_defines.txt'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'NUM_TECH_ALTERNATIVES = {options}\nTECH_WEIGHT_PREVIOUS_OPTION = 0.5\n',
                    encoding='utf-8')
    return path


def benchmark(game=DEFAULT_GAME, repeats=9):
    if repeats < 3:
        raise ValueError('Need repeated timings')
    version, _, files = _capture(game, None, (), ())
    reference = Catalog(game)
    cache = CatalogCache()
    cache.read(game)
    samples = {k: [] for k in ('direct', 'cold', 'hot', 'changed')}
    tmp = Path('work/tmp').resolve()
    tmp.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='assets23-', dir=tmp) as owned:
        # Real technology, tiers and variables. Only the two defines change.
        mods = [('fixture', Path(owned))]
        changing = CatalogCache()
        path = _fixture(owned, 6)
        changing.read(game, mods=mods)
        for i in range(repeats + 2):
            expected = 7 if i % 2 == 0 else 6
            _fixture(owned, expected)
            overlay = Catalog(common=_Common({**files, Path('defines/00_defines.txt'): path.read_bytes()}))
            if overlay.options != expected:
                raise AssertionError('Overlay did not apply')
            for kind in list(samples)[::1 if i % 2 == 0 else -1]:
                start = perf_counter_ns()
                if kind == 'direct':
                    actual = Catalog(game)
                elif kind == 'cold':
                    actual = CatalogCache().read(game)
                elif kind == 'hot':
                    actual = cache.read(game)
                else:
                    actual = changing.read(game, mods=mods)
                elapsed = (perf_counter_ns() - start) / 1e6
                if vars(actual) != vars(overlay if kind == 'changed' else reference):
                    raise AssertionError(f'{kind} differs from fresh parse')
                if i >= 2:
                    samples[kind].append(elapsed)
    if cache.builds != 1 or cache.hits != repeats + 2 or changing.hits:
        raise AssertionError('Unexpected cache reuse')
    med = {k: median(v) for k, v in samples.items()}
    return dict(version=version, rows=len(reference.rows), files=len(files),
                snapshot_bytes=sum(map(len, files.values())), warmups=2, repeats=repeats,
                changed='generated numeric defines overlay, all other files installed',
                median_ms=med, speedup_hot=med['direct']/med['hot'], samples_ms=samples)


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--game', type=Path, default=DEFAULT_GAME)
    cli.add_argument('--repeats', type=int, default=9)
    print(json.dumps(benchmark(**vars(cli.parse_args())), allow_nan=False))
