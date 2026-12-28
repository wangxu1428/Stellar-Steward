"""Price interruptions in training. Freeze two objectives before fresh evaluation."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from . import ablate49, league49, search49, dynamic28 as sim, tools32
from .audit49 import difference

PRICES = (0., .15, .6, 2.4)
SEEDS = (921001, 922001, 923001)


def samples(fit):
    # Derived solely from the training scenario. No use of the shifted domain.
    yield 'normal', fit, False
    yield 'stress', fit, True
    yield 'long_war', dict(fit, war_span=[x*1.5 for x in fit['war_span']]), True


def select(records, names, conservative):
    def rank(key):
        scores = [r[key] for r in records.values()]
        gains = [r[key]['success'] - r['forecast']['success'] for r in records.values()]
        return min(gains), sum(gains), -sum(s['short'] for s in scores)

    candidates = [k for k in names if not conservative or
                  all(r[k]['short'] <= r['forecast']['short'] for r in records.values())]
    # The fallback participates in both contests on exactly the same terms.
    return max(['forecast'] + candidates, key=rank)


def paired(mask, base):
    gained = int((mask & ~base).sum())
    lost = int((base & ~mask).sum())
    return dict(added=gained, removed=lost, **difference(len(mask), gained, lost))


def compare(case, policies):
    states = {k: sim.play(case, p)[0] for k, p in policies.items()}
    masks = {k: sim.score(s) for k, s in states.items()}
    outages = {k: s.short > 0 for k, s in states.items()}
    reference = max(league49.RULES, key=lambda k: masks[k].sum())
    return dict(strongest=reference, scores={
        k: dict(tools32.record(s), mean_unserved=float(s.short.mean()),
                win_vs_best=paired(masks[k], masks[reference]),
                outage_vs_best=paired(outages[k], outages[reference]),
                win_vs_frozen=paired(masks[k], masks['frozen']),
                outage_vs_frozen=paired(outages[k], outages['frozen']))
        for k, s in states.items()})


def run(source, frozen, out, *, quick=False):
    raw = source.read_bytes()
    original = json.loads((frozen/'selection.json').read_bytes())
    if original['source_sha256'] != hashlib.sha256(raw).hexdigest():
        raise ValueError('wrong environment for baseline')
    data = json.loads(raw)
    fit = league49.scenario(data['fit'])
    first = original['selected']
    incumbent = (search49.Policy(search49.START, int(fit['gap'])) if first == 'initial'
                 else ablate49.load_model(frozen, first))
    out.mkdir(parents=True, exist_ok=False)
    n, rounds, pop, nv, nt = ((64, 3, 8, 256, 512) if quick else (768, 16, 24, 16384, 32768))
    candidates = {'forecast': sim.forecast, 'frozen': incumbent}
    costs, hashes = {}, {}
    for seed in SEEDS[:1] if quick else SEEDS:
        for i, price in enumerate(PRICES):
            model, stats = search49.train(fit, seed, n, rounds, pop, .125, outage_cost=price)
            key = f'price{i}-{seed}'
            path = out/(key+'.json')
            model.save(path)
            restored = search49.Policy.load(path)
            np.testing.assert_array_equal(model.w, restored.w)
            candidates[key] = restored
            hashes[key] = hashlib.sha256(path.read_bytes()).hexdigest()
            costs[key] = {k: stats[k] for k in ('episodes', 'outage_cost', 'seed', 'replayed')}

    validation = {}
    for i, (name, cfg, hard) in enumerate(samples(fit)):
        case = sim.prepare(cfg, nv, 933001+i, hard)
        validation[name] = {k: tools32.record(sim.play(case, p)[0]) for k, p in candidates.items()}
    names = list(candidates)[1:]
    chosen = dict(growth=select(validation, names, False), continuity=select(validation, names, True))
    # Price-zero comparator and positive-price winners are frozen here as well.
    for i in range(len(PRICES)):
        chosen['price'+str(i)] = select(validation, [k for k in names if k.startswith(f'price{i}-')], False)
    plan = dict(selected=chosen, validation=validation, training=costs, hashes=hashes,
                source_sha256=original['source_sha256'], baseline=first, quick=quick,
                criterion='continuity requires no excess outage on validation, then maximin successes vs forecast',
                live_approved=False)
    league49.write(out/'selection.json', plan)
    shifted = league49.scenario(data['test'])
    policies = dict(league49.RULES, frozen=incumbent, **{k:candidates[v] for k,v in chosen.items()})
    tests = {}
    for i, (name, cfg, hard) in enumerate((('normal', fit, False), ('stress', fit, True),
                                           ('transfer', shifted, False), ('transfer_stress', shifted, True))):
        seed = 941001+i
        tests[name] = dict(seed=seed, **compare(sim.prepare(cfg, nt, seed, hard), policies))
    result = dict(plan, tests=tests)
    league49.write(out/'report.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('frozen', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--quick', action='store_true')
    args = parser.parse_args()
    report = run(args.source, args.frozen, args.out, quick=args.quick)
    print(report['selected'])
    for name, row in report['tests'].items():
        c = row['scores']['continuity']
        print(name, 'wins vs best rule (pp)', c['win_vs_best']['points'],
              'outages vs same rule (pp)', c['outage_vs_best']['points'])
