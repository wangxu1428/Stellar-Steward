"""Select a price on the archived validation table and replicate on unused seeds."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from . import ablate49, league49, risk49, search49, dynamic28 as sim

REPLICATION_SEEDS = (961103, 962103, 963103)


def choose(validation, price):
    """Maximize worst-case net gain. Only validation enters this decision."""
    if type(price) not in (float, int) or not math.isfinite(price) or price < 0:
        raise ValueError('invalid price')
    if not validation:
        raise ValueError('empty validation')
    rows = list(validation.values())
    keys = list(rows[0])
    if 'forecast' not in keys or any(set(row) != set(keys) for row in rows):
        raise ValueError('incomplete validation')

    def rank(name):
        net, victories = [], []
        for row in rows:
            base = row['forecast']
            cur = row[name]
            n = cur['n']
            if n < 1 or n != base['n']:
                raise ValueError("unpaired validation")
            wins = (cur['success'] - base['success'])/n
            extra = (cur['short'] - base['short'])/n
            net.append(wins - price*extra)
            victories.append(wins)
        # Provide a protected option distinct from unconstrained growth.
        return (min(victories) >= 0, min(net), sum(net), sum(victories))
    return max(keys, key=rank)


def restore(name, folder, plan, incumbent):
    if name == 'forecast':
        return sim.forecast
    if name == 'frozen':
        return incumbent
    if name not in {f'price{i}-{seed}' for i in range(len(risk49.PRICES)) for seed in risk49.SEEDS}:
        raise ValueError('unknown candidate')
    path = folder/(name+'.json')
    if hashlib.sha256(path.read_bytes()).hexdigest() != plan['hashes'][name]:
        raise ValueError('checkpoint hash mismatch')
    return search49.Policy.load(path)


def run(source, frozen, folder, out, *, price=1., quick=False):
    raw = source.read_bytes()
    plan = json.loads((folder/'selection.json').read_bytes())
    baseline = json.loads((frozen/'selection.json').read_bytes())
    if (hashlib.sha256(raw).hexdigest() != plan['source_sha256'] or
            plan['source_sha256'] != baseline['source_sha256'] or
            plan['baseline'] != baseline['selected']):
        raise ValueError('incompatible experiments')
    cfg = json.loads(raw)
    train = league49.scenario(cfg['fit'])
    first = plan['baseline']
    incumbent = (search49.Policy(search49.START, int(train['gap'])) if first == 'initial'
                 else ablate49.load_model(frozen, first))
    choices = {'priced': choose(plan['validation'], price),
               'continuity': plan['selected']['continuity'], 'growth': plan['selected']['growth']}
    models = {k:restore(name, folder, plan, incumbent) for k, name in choices.items()}
    policies = dict(league49.RULES, frozen=incumbent, **models)
    n, seeds = (512, REPLICATION_SEEDS[:1]) if quick else (32768, REPLICATION_SEEDS)
    out.mkdir(parents=True, exist_ok=False)
    manifest = dict(selected=choices, price=price, n=n, seeds=list(seeds), live_approved=False,
                    source_sha256=plan['source_sha256'],
                    risk_plan_sha256=hashlib.sha256((folder/'selection.json').read_bytes()).hexdigest())
    league49.write(out/'selection.json', manifest)
    shifted = league49.scenario(cfg['test'])
    trials = {}
    for i, (name, config, hard) in enumerate((('normal', train, False), ('stress', train, True),
                                              ('transfer', shifted, False), ('transfer_stress', shifted, True))):
        rows = []
        for base in seeds:
            case = sim.prepare(config, n, base+i, hard)
            rows.append(dict(seed=base+i, **risk49.compare(case, policies)))
        trials[name] = rows

    # Compare each pair with that round's best single rule. Avoid treating
    # different policies on the same case as independent observations.
    totals = {}
    for name, rows in trials.items():
        totals[name] = {}
        for key in ('priced', 'continuity', 'growth', 'frozen'):
            scores = [row['scores'][key] for row in rows]
            total = sum(x['n'] for x in scores)
            def pool(metric):
                added = sum(x[metric]['added'] for x in scores)
                removed = sum(x[metric]['removed'] for x in scores)
                return dict(added=added, removed=removed, **risk49.difference(total, added, removed))
            scoresum = {k:sum(x[k] for x in scores) for k in ['n', 'success', 'short']}
            totals[name][key] = dict(scoresum, **{k:pool(k) for k in (
                'win_vs_best', 'outage_vs_best', 'win_vs_frozen', 'outage_vs_frozen')},
                trials_ahead=sum(x['win_vs_best']['points'] > 0 for x in scores),
                trials_no_extra_outages=sum(x['outage_vs_best']['points'] <= 0 for x in scores),
                unserved_per_case=float(np.mean([x['mean_unserved'] for x in scores])))
    result = dict(manifest, trials=trials, totals=totals)
    league49.write(out/'report.json', result)
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for key in ('source', 'frozen', 'risk', 'out'):
        p.add_argument(key, type=Path)
    p.add_argument('--price', type=float, default=1.)
    p.add_argument('--quick', action='store_true')
    a = p.parse_args()
    result = run(a.source, a.frozen, a.risk, a.out, price=a.price, quick=a.quick)
    print(result['selected'])
    for key, total in result['totals'].items():
        scores = total['priced']
        print(key, scores['n'], 'wins pp', scores['win_vs_best']['points'],
              'outages pp', scores['outage_vs_best']['points'])
