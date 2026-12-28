"""Paired holdout audit for a frozen policy. No logging of raw states or model input."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from . import dynamic28 as sim, league49, cpu49, search49, tools32
from .audit49 import difference


def load_model(folder, key):
    if key in league49.RULES:
        return league49.RULES[key]
    if key == 'initial':
        raise ValueError("initial needs the training window")
    valid = {f'{family}-{seed}' for family in ('linear','search','replay') for seed in league49.SEEDS}
    if key not in valid:
        raise ValueError("unknown checkpoint")
    linear = key.startswith('linear-')
    path = folder/(key+('.npz' if linear else '.json'))
    frozen = json.loads((folder/'selection.json').read_bytes())
    expected = frozen.get('training', {}).get(key, {}).get('sha256')
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError('checkpoint hash mismatch')
    return (cpu49 if linear else search49).Policy.load(path)


def intervention(model, rule, parts, *, opening=True):
    """Use the specified bits once or throughout. Replan at each observed state."""
    if parts not in (1, 2, 3):
        raise ValueError('unknown intervention')
    def play(view):
        old = rule(view)
        if opening and view.left != 240:
            return old
        new = model(view)
        return (old & (3 ^ parts)) | (new & parts)
    return play


def compare(state, base):
    won = sim.score(state)
    previous = sim.score(base)
    only = int((won & ~previous).sum())
    lost = int((previous & ~won).sum())
    record = tools32.record(state)
    return dict(record, only=only, lost=lost, **difference(len(won), only, lost))


def check(case, model, rule):
    view = sim.see(case[0], case[1], 0, 0)
    base_action, candidate = rule(view), model(view)
    base = sim.play(case, rule)[0]
    choices = dict(job_only=1, technology_only=2, both=3)
    rows = {key: compare(sim.play(case, intervention(model, rule, part))[0], base)
            for key, part in choices.items()}
    for key, part in (("jobs_all", 1), ("technology_all", 2)):
        mixed = intervention(model, rule, part, opening=False)
        rows[key] = compare(sim.play(case, mixed)[0], base)
    full, history = sim.play(case, model, True)
    rows['full'] = compare(full, base)
    # Compare alternatives at the policy's own states, not on the rule's history.
    changed_jobs = changed_cards = decisions = 0
    for obs, command in history:
        standard = rule(obs)
        changed_jobs += int(((standard ^ command) & 1).sum())
        changed_cards += int((sim.pick(obs, command) != sim.pick(obs, standard)).sum())
        decisions += len(command)
    # The preference bit can change even when both priorities pick the same offer.
    card_diff = sim.pick(view, candidate) != sim.pick(view, base_action)
    job_diff = (candidate ^ base_action) & 1
    if not card_diff.any() and (rows["technology_only"]["only"] or rows["technology_only"]["lost"]):
        raise AssertionError("same tech changed the outcome")
    if not job_diff.any() and (rows["job_only"]["only"] or rows["job_only"]["lost"]):
        raise AssertionError("same job changed the outcome")
    return dict(reference=tools32.record(base), effects=rows,
                trajectory=dict(decisions=decisions, job_changed=changed_jobs,
                                technology_changed=changed_cards),
                opening=dict(technology_changed=int(card_diff.sum()),
                             job_changed=int(job_diff.sum()),
                             to_forge=int((job_diff & candidate).sum()),
                             to_lab=int((job_diff & base_action).sum()),
                             visible_war=int((view.war>0).sum())))


def run(source, folder, n=32768):
    if n < 1:
        raise ValueError('expected a positive sample size')
    raw = source.read_bytes()
    selection = json.loads((folder/'selection.json').read_bytes())
    if hashlib.sha256(raw).hexdigest() != selection['source_sha256']:
        raise ValueError('use the same environment definition as in training')
    data = json.loads(raw)
    key = selection['selected']
    if key == 'initial':
        model = search49.Policy(search49.START, int(data['fit']['gap']))
    else:
        model = load_model(folder, key)
    rows = {}
    for i, (source_key, hard) in enumerate((('fit', False), ('fit', True), ('test', False), ('test', True))):
        seed = 878101+i
        name = ('transfer' if source_key == 'test' else 'normal') + ('_stress' if hard else '')
        case = sim.prepare(league49.scenario(data[source_key]), n, seed, hard)
        rows[name] = dict(seed=seed, **check(case, model, sim.forecast))
    return dict(frozen=key, reference='forecast', splits=rows, live_approved=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('source', type=Path)
    p.add_argument('folder', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--n', type=int, default=32768)
    args = p.parse_args()
    result = run(args.source, args.folder, args.n)
    league49.write(args.out, result)
    for split, row in result['splits'].items():
        print(split, {k:v['points'] for k,v in row['effects'].items()})
