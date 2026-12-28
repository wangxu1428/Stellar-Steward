"""Rolling one-month backtest on matched 4.6.2 country panels.

Fit one choice per resource across all controllers on the first two thirds.
Also fit on the first half and screen each controller/resource in the next
sixth. Freeze both before replaying the final third. Only dated opening flows
enter an estimate. Closing income and prior stock surprises are never features.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from . import drift17, forecast18, observer, panel17, reconcile, residual18


def predict(history):
    """One resource, oldest first, ending at the forecast boundary."""
    rates = [v['net'] for v in history[-10:]]
    changes = [b-a for a, b in zip(rates, rates[1:])]
    base = rates[-1]
    return dict(opening=base,
                drift17=base+drift17.correction(history),
                trend18=base+forecast18.correction(history),
                median5=base+(median(changes[-5:]) if len(changes) >= 5 else 0),
                median9=base+(median(changes) if len(changes) >= 9 else 0),
                guarded5=base+(median([0, 0, *changes[-5:]]) if len(changes) >= 5 else 0))


def _load(profiles):
    panels = {}
    rosters = set()
    calendars = set()
    baselines = set()
    for path in map(Path, profiles):
        plan = json.loads((path/'plan.json').read_bytes())
        result = json.loads((path/'result.json').read_bytes())
        raw = (path/'logs/game.log').read_bytes()
        arm = result['controller']
        if (result['run_id'] != plan['run_id'] or result['build'] != '4.6.2'
                or result['kind'] != 'game' or result['script_alerts']
                or result['log_hash'] != sha256(raw).hexdigest()
                or result['baseline'] != plan['params']['baseline']
                or arm != plan['params']['controller'] or arm in panels):
            raise ValueError('Invalid profile or duplicate controller')
        baselines.add(result['baseline'])
        records = panel17.read(raw.decode('utf8', errors='replace'), plan)
        saved = defaultdict(list)
        if 'panel_rule' in plan:
            for line in (path/'panel_forecasts.jsonl').read_text('utf8').splitlines():
                record = json.loads(line)
                if type(record['late']) is not bool:
                    raise ValueError('Missing receipt timing')
                saved[record['forecast']['run_id']].append(record)
            if saved.keys() != records.keys():
                raise ValueError('Forecast roster mismatch')
        panels[arm] = {}
        for tag, (who, frames) in records.items():
            cid = who['country_id']
            if cid in panels[arm] or any(b['days_passed'] - a['days_passed'] != 30
                                        for a, b in zip(frames, frames[1:])):
                raise ValueError('Duplicate country or incomplete month')
            calendars.add(tuple(f['date'] for f in frames))
            archived = saved.get(tag)
            if archived is not None and len(archived) != len(frames)-1:
                raise ValueError('Incomplete forecast archive')
            panels[arm][cid] = frames, archived
        rosters.add(tuple(sorted(panels[arm])))
    if (len(calendars) != 1 or len(rosters) != 1 or len(baselines) != 1
            or set(panels) != {'native', 'rule18', 'gpu18'}):
        raise ValueError('Need three matched profiles')
    return panels, calendars.pop()


def _cases(panels, begin, end):
    for arm, countries in panels.items():
        for cid, (frames, saved) in countries.items():
            for i in range(begin, end):
                current = frames[i]
                past = frames[max(0, i-9):i+1]
                forecasts = {r: predict([f['resources'][r] for f in past])
                             for r in observer.RESOURCES}
                timing = 'unknown'
                if saved is not None:
                    item = saved[i]
                    timing = 'late' if item['late'] else 'on_time'
                    for key, model in [('forecast', 'drift17'), ('trend', 'trend18')]:
                        if key == 'trend' and key not in item:
                            continue
                        record = item[key]
                        if (record['start_digest'] != reconcile._digest(current)
                                or record['date'] != current['date']
                                or record['expected'] != {r: f[model] for r, f in forecasts.items()}):
                            raise ValueError('Archived opening forecast mismatch')
                # No ending stock or ending rate was consulted above.
                for resource, predictions in forecasts.items():
                    opening = current['resources'][resource]
                    closing = frames[i+1]['resources'][resource]
                    actual = closing['stock'] - opening['stock']
                    yield (arm, cid, resource, i, timing, actual, predictions,
                           residual18._score(actual, closing['net'])['ok'],
                           residual18._score(opening['revenue']-opening['expenses'],
                                             opening['net'])['ok'])


def _metrics(actual, predictions, close_match, ledger_match):
    base = residual18._score(actual, predictions['opening'])
    row = dict(n=1, ledger_mismatch=int(not ledger_match),
               opening_miss_close_match=int(not base['ok'] and close_match))
    for model, value in predictions.items():
        score = residual18._score(actual, value)
        row[model+'_failed'] = int(not score['ok'])
        row[model+'_absolute_sum'] = score['abs_error']
        row[model+'_fixed'] = int(not base['ok'] and score['ok'])
        row[model+'_regressed'] = int(base['ok'] and not score['ok'])
    return row


def _nonworse(row, model):
    return all(row[model+k] <= row['opening'+k] for k in ('_failed', '_absolute_sum'))


def fit(panels, split):
    """Choose only on training, refusing aggregate improvements that hurt an arm."""
    groups = defaultdict(Counter)
    resources = defaultdict(Counter)
    for arm, _, r, _, _, actual, predictions, close, ledger in _cases(panels, 0, split):
        row = _metrics(actual, predictions, close, ledger)
        groups[arm, r].update(row)
        resources[r].update(row)
    policy = {}
    for r, row in resources.items():
        candidates = [k.removesuffix('_failed') for k in row if k.endswith('_failed')]
        valid = [m for m in candidates if row[m+'_failed'] < row['opening_failed']
                 and all(_nonworse(groups[a, r], m) for a in panels)]
        policy[r] = min(valid, key=lambda m: (row[m+'_failed'], row[m+'_absolute_sum']),
                        default='opening')
    return policy, dict(resources)


def screen(panels, initial, split):
    """Select or reject each pre-trained choice with a disjoint validation set."""
    if not 0 < initial < split:
        raise ValueError('Missing training or screening interval')
    trained, _ = fit(panels, initial)
    validation = defaultdict(Counter)
    for arm, _, r, _, _, actual, predictions, close, ledger in _cases(panels, initial, split):
        pair = dict(opening=predictions['opening'], candidate=predictions[trained[r]])
        validation[arm, r].update(_metrics(actual, pair, close, ledger))
    choices = {arm: {} for arm in panels}
    for (arm, r), m in validation.items():
        accept = (m['candidate_fixed'] > m['candidate_regressed']
                  and m['candidate_absolute_sum'] <= m['opening_absolute_sum'])
        choices[arm][r] = trained[r] if accept else 'opening'
    return trained, choices, [dict(controller=a, resource=r, **m)
                              for (a, r), m in validation.items()]


def _holdout(panels, dates, split, choices):
    groups = defaultdict(Counter)
    countries = defaultdict(Counter)
    resources = defaultdict(Counter)
    arms = defaultdict(Counter)
    receipts = defaultdict(Counter)
    total = Counter()
    examples = {}
    for arm, cid, r, i, timing, actual, estimates, close, ledger in _cases(panels, split, len(dates)-1):
        predictions = {k: estimates[k] for k in ('opening', 'drift17', 'trend18')}
        predictions['chosen'] = estimates[choices[arm][r]]
        metrics = _metrics(actual, predictions, close, ledger)
        for bucket in (groups[arm, r], countries[arm, cid, r], resources[r], arms[arm],
                       receipts[timing], total):
            bucket.update(metrics)
        if metrics['chosen_failed']:
            reason = 'new_miss' if metrics['chosen_regressed'] else 'still_unresolved'
            key = arm, cid, r, reason
            error = metrics['chosen_absolute_sum']
            if key not in examples or examples[key]['absolute_error'] < error:
                examples[key] = dict(controller=arm, country_id=cid, resource=r,
                                     start=dates[i], end=dates[i+1], reason=reason,
                                     timing=timing, predictions=predictions, actual=actual,
                                     absolute_error=error, closing_net_matches=close)
    # This gate never reselects a model on the test set.
    worse = [[a, r] for (a, r), m in groups.items() if not _nonworse(m, 'chosen')]
    eligible = total['chosen_failed'] < total['opening_failed'] and not worse
    return dict(holdout=total, by_resource=dict(resources),
                by_controller=dict(arms), by_timing=dict(receipts),
                controller_resources=[dict(controller=a, resource=r, **m)
                                      for (a, r), m in groups.items()],
                country_resources=[dict(controller=a, country_id=cid, resource=r, **m)
                                   for (a, cid, r), m in countries.items()],
                worse_controller_resources=worse, passed_holdout_gate=eligible,
                largest_misses=list(examples.values()))


def evaluate(panels, dates):
    n = len(dates)-1
    if n < 3:
        raise ValueError('Need a training and holdout interval')
    initial, split = n//2, 2*n//3
    policy, train = fit(panels, split)
    trained, choices, validation = screen(panels, initial, split)
    basic = _holdout(panels, dates, split, {arm: policy for arm in panels})
    robust = _holdout(panels, dates, split, choices)
    robust.update(train_months=initial, validation_months=split-initial,
                  first_validation=dates[initial], candidates=trained,
                  policy=choices, validation=validation)
    return dict(build='4.6.2', first=dates[0], split=dates[split], last=dates[-1],
                train_months=split, holdout_months=n-split, policy=policy,
                abs_tol=residual18.ABS_TOL, rel_tol=residual18.REL_TOL,
                training_by_resource=train, robust=robust, **basic)


def verify(profiles):
    return evaluate(*_load(profiles))


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('profiles', type=Path, nargs=3)
    cli.add_argument('--out', type=Path, required=True)
    args = cli.parse_args()
    report = verify(args.profiles)
    with args.out.open('x', encoding='utf8') as out:
        json.dump(report, out, allow_nan=False)
    for key, section in [('basic', report), ('robust', report['robust'])]:
        print(key, json.dumps({k: section[k] for k in ('holdout', 'passed_holdout_gate',
                                                       'worse_controller_resources')}))
