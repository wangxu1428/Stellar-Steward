"""Descriptive Stellaris laboratory trajectories from a complete isolated game.log.

Run from the repository root with python -m research.trajectory14 PATH_TO_GAME_LOG.
No automatic profile discovery, save access, game commands or report files.
A log alone cannot authenticate the process, controller, baseline or outcome.
"""
from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
import json
from pathlib import Path
import re
from statistics import fmean

from lab import advisor, attrition, civil, crisis, doctrine, fleet, observer, parity, program, progress, reconcile
from lab.program import CRISIS_DAY, VERSION, date, day

_CORE = ('alloys', 'energy', 'minerals', 'food', 'consumer_goods', 'trade', 'unity')
_RESEARCH = ('physics', 'society', 'engineering')
_MEASURES = ('research_net', *_RESEARCH, 'mobile_power', 'naval_used', 'naval_cap', 'naval_ratio')
_GROUND = {'DEFENSE_WON', 'DEFENSE_LOST', 'ZERO_POPS_BOMBARDMENT', 'ZERO_POPS_GROUND'}
_TAG = re.compile(r'SSTLAB\|1\|([a-z][a-z0-9_]{0,39})\|READY\|')
_STREAMS = re.compile(r'SST_(?:FLEET|PARITY|ATTRITION|PROGRESS|DOCTRINE|ARM|CIVIL)\|')


def _require(ok):
    if not ok:
        raise ValueError('Evidence mismatch')


def _read(text, plan):
    """Validate calendars independently of the optional private launch manifest."""
    _require(re.findall(r'Game Version: [^\n]*?v([0-9.]+)', text) == [VERSION])
    tags = _TAG.findall(text)
    _require(len(tags) == 1)
    tag = tags[0]
    _require(all(text.startswith(tag + '|', m.end()) for m in _STREAMS.finditer(text)))
    marks, arms = [], []
    for line in text.splitlines():
        if 'SSTLAB|' in line:
            fields = line.split('SSTLAB|', 1)[1].strip().split('|')
            _require(line.count('SSTLAB|') == 1 and len(fields) == 4 and fields[:2] == ['1', tag])
            marks.append((fields[2], day(fields[3])))
        if 'SST_ARM|' in line:
            fields = line.split('SST_ARM|', 1)[1].strip().split('|')
            _require(line.count('SST_ARM|') == 1 and len(fields) == 3 and fields[0] == tag)
            arms.append((fields[1], fields[2]))
    start = marks[0][1]
    events = attrition.parse_attrition(text, tag)
    loss = next((day(e['date']) for e in events if e['kind'] == 'END_LOSS'), None)
    if loss is None:
        _require(marks[-1][0] == 'END' and marks[-1][1] % 30 == 0)
        stop = marks[-1][1]
    else:
        stop = loss
    _require(0 < stop - start <= 72000)
    _require(all(start <= day(e['date']) <= stop for e in events))
    # Progress can receive completed actions after its last annual checkpoint,
    # especially before a terminal loss. Validate dates even for those actions.
    for stamp in re.findall(r'SST_PROGRESS\|[^|\r\n]+\|ACTION\|([^|\r\n]+)\|', text):
        _require(start <= day(stamp) <= stop)
    # A loss on a checkpoint day can precede or follow that day's measurement.
    years = list(range(start - start % 360 + 360, stop, 360))
    expected = [('READY', start), ('OPEN', start), ('CONTROL', start + 1)]
    expected.extend(('MEASURE', d) for d in years)
    if loss is None:
        expected.append(('END', stop))
    elif marks[-1][1] == stop:
        kind = marks[-1][0]
        _require((kind == 'END' and stop % 30 == 0) or (kind == 'MEASURE' and stop % 360 == 0))
        expected.append((kind, stop))
    _require(expected == marks)
    dates = [date(d) for kind, d in marks if kind in ('OPEN', 'MEASURE', 'END')]
    frames = reconcile.validate_snapshots(observer.parse_log(text, tag), tag)
    calendar = [start, *range(start - start % 30 + 30, stop, 30)]
    if loss is None or (stop % 30 == 0 and frames[-1]['days_passed'] == stop):
        calendar.append(stop)
    _require(len(frames) == len(calendar))
    for i, (f, d) in enumerate(zip(frames, calendar)):
        _require(f['days_passed'] == d and f['date'] == date(d))
        _require(f['source'] == ('pulse' if i else 'manual'))
    _require(set(dates) <= {f['date'] for f in frames})
    fleets = fleet.parse_series(text, tag)
    stages = progress.parse_progress_series(text, tag)
    diffs = parity.parse_parity_series(text, tag)
    trials = doctrine.parse_doctrine_series(text, tag)
    for rows in (fleets, stages, trials) if trials else (fleets, stages):
        _require([row['date'] for row in rows] == dates)
    # A literal unknown reading is valid. An absent line is not.
    parity_size = 2 + sum(len(group) for group in parity._SCHEMA.values())
    _require(text.count('SST_PARITY|') == len(diffs) * parity_size)
    _require([r['date'] for r in diffs] == [dates[0], date(start + 1), *dates[1:]])
    _require(all(r['is_multiplayer'] is False and r['is_ironman'] is False for r in diffs))
    _require(len({s['policy_active'] for s in stages}) == 1)
    arm = arms[0][0] if arms else None
    if arms:
        _require(arm in program._SPRINT and not trials and 'SSTADV|' not in text)
        _require(arms == [(arm, d) for d in dates])
        _require(stages[0]['policy_active'] == (arm in program._ACTIVE))
    civil_rows = None
    if 'SST_CIVIL|' in text or (plan is not None and plan.get('civil') == 1):
        civil_rows = civil.parse_civil(text, tag)
        _require([r['date'] for r in civil_rows] == [f['date'] for f in frames[1:]])
    if plan is not None:
        end = plan['stop']
        _require(plan['run_id'] == tag and plan['start'] == start and type(end) is int)
        _require(end % 30 == 0 and stop <= end <= start + 72000)
        _require((end == stop) if loss is None else (marks[-1][0] != 'END' or end == stop))
        controller = plan['params']['controller']
        template = plan['template']
        _require(controller in program._CONTROLLERS)
        _, scheduled = program._schedule(start, end, template, controller)
        _require(plan['checkpoint_dates'] == list(map(date, scheduled)))
        if controller in program._SPRINT:
            _require(arm == controller and plan['policy']['sprint']['verified'] == 'static_round_trip')
        else:
            _require(arm is None)
        _require(bool(trials) == (controller in doctrine.BRANCHES))
        _require(all(t['branch'] == controller for t in trials))
        _require(stages[0]['policy_active'] == (controller in program._ACTIVE))
        _require(('SSTADV|' in text) == (controller == 'advisor'))
        planned = template in ('smoke', 'contingency')
        _require(planned or 'SSTCR|' not in text)
        if planned and (loss is None or stop > (0 if template == 'smoke' else CRISIS_DAY)):
            _require('SSTCR|' in text)
    if 'SSTADV|' in text:
        _require(plan is not None)
        advice = advisor.parse_advisor_series(text, tag, plan['advisor'])
        _require([r['date'] for r in advice] == dates and all(r['clean'] for r in advice))
    combat = None
    if 'SSTCR|' in text:
        combat = crisis.parse_crisis(text, tag)
        if plan is not None:
            _require(combat['mode'] == ('smoke' if template == 'smoke' else 'challenge'))
        for line in text.splitlines():
            if 'SSTCR|' in line:
                stamp = line.split('SSTCR|', 1)[1].split('|')[3]
                _require(start <= float(stamp) <= stop)
        if not combat['blocked']:
            _require(combat['begin'] and combat['samples'])
            launch = combat['begin']['day']
            if launch < stop:
                _require(any(s['phase'] == 'DAY1' for s in combat['samples']))
    return frames, fleets, stages, diffs, events, combat, stop, loss, arm, civil_rows


def _delta(old, new):
    return None if old is None or new is None else round(new - old, 8)


def _mean(values):
    return round(fmean(values), 8) if values and None not in values else None


def _gaps(frames, targets):
    """Summaries of quoted monthly rates. These sums are not actual spending."""
    out = {}
    for name, target in targets.items():
        cells = [f['resources'][name] for f in frames]
        gaps = [max(0, target - r['net']) for r in cells]
        longest = streak = 0
        first = None
        for f, gap in zip(frames, gaps):
            if gap > 0:
                first = first or f['date']
                streak += 1
                longest = max(longest, streak)
            else:
                streak = 0
        out[name] = dict(target_net=target, below=sum(g > 0 for g in gaps),
                         first_below=first, longest_below_months=longest,
                         peak_gap=round(max(gaps), 8), mean_gap=round(fmean(gaps), 8),
                         mean_net=_mean([r['net'] for r in cells]),
                         min_stock=min(r['stock'] for r in cells),
                         last_gap=round(gaps[-1], 8))
    return out


def _at_checkpoints(frames, fleets, stages, events, combat, window, targets):
    index = {f['date']: i for i, f in enumerate(frames)}
    rows = []
    for fl, stage in zip(fleets, stages):
        i = index[fl['date']]
        f = frames[i]
        stock = {k: f['resources'][k]['stock'] for k in targets}
        net = {k: f['resources'][k]['net'] for k in targets}
        branches = {k: fl[k] for k in _RESEARCH}
        used, cap = fl['naval_used'], fl['naval_cap']
        ratio = round(used / cap, 8) if cap and used is not None else None
        row = dict(date=f['date'], owned_planets=f['meta']['colonies'], size=f['meta']['size'],
                   at_war='at_war' in stage['flags'], mobile_power=fl['total'],
                   mobile_fleets=fl['count'], naval_used=used, naval_cap=cap, naval_ratio=ratio,
                   research_net=None if None in branches.values() else round(sum(branches.values()), 8),
                   tech_count=stage['values']['num_researched_techs'], **branches,
                   shipyard_base_slots=stage['base_shipyard_slots'], stock=stock, net=net)
        # N successive settled monthly pulse readings ending at this checkpoint.
        if i >= window:
            row['rolling'] = _gaps(frames[i-window+1:i+1], targets)
        else:
            row['rolling'] = None
        if rows:
            prev = rows[-1]
            left, right = day(prev['date']), f['days_passed']
            dt = right - left
            changes = {k: _delta(prev[k], row[k]) for k in (*_MEASURES, 'owned_planets')}
            changes['days'] = dt
            changes['stock'] = {k: _delta(prev['stock'][k], stock[k]) for k in stock}
            changes['net'] = {k: _delta(prev['net'][k], net[k]) for k in net}
            changes['per_month'] = {k: round(changes[k] * 30 / dt, 8) if changes[k] is not None else None
                                    for k in ('mobile_power', 'naval_used', 'naval_cap')}
            records = Counter(e['kind'] for e in events if left < day(e['date']) <= right)
            changes['events'] = dict(records)
            changes['war_signal'] = (row['at_war'] or prev['at_war'] or
                                     any(k.startswith('WAR_') or k in _GROUND for k in records))
            battles = [b for b in (combat or {}).get('battles', []) if left < b['day'] <= right]
            changes['country_battles'] = len(battles)
            changes['country_battles_lost'] = sum(not b['won'] for b in battles)
            row['change'] = changes
        rows.append(row)
    return rows


def _around(frames, snapshots, anchors, window, keys):
    """Symmetric event windows exclude the event day, including ambiguous tick order."""
    span = 30 * window
    result = []
    aligned = [f for f in frames if f['days_passed'] % 30 == 0]
    monthly_days = [f['days_passed'] for f in aligned]
    checkpoint_days = [day(s['date']) for s in snapshots]
    anchor_days = [day(a[0]) for a in anchors]
    for stamp, kind, count in anchors:
        t = day(stamp)
        def side(direction):
            def bounds(days):
                if direction < 0:
                    return slice(bisect_left(days, t - span), bisect_left(days, t))
                return slice(bisect_right(days, t), bisect_right(days, t + span))
            months = aligned[bounds(monthly_days)]
            points = snapshots[bounds(checkpoint_days)]
            means = {k: _mean([r[k] for r in points]) for k in _MEASURES}
            for k in keys:
                for field in ('net', 'stock'):
                    means[k + '_' + field] = _mean([r['resources'][k][field] for r in months])
            return dict(months=len(months), checkpoints=[s['date'] for s in points], mean=means)
        before, after = side(-1), side(1)
        full = before['months'] == after['months'] == window
        n = min(len(before['checkpoints']), len(after['checkpoints']))
        # Missing or clipped windows are not compared. Sparse observations
        # retain their own dates and are never repeated between checkpoints.
        delta = {k: _delta(v, after['mean'][k]) if full else None for k, v in before['mean'].items()}
        nearby = bisect_right(anchor_days, t + span) - bisect_left(anchor_days, t - span) - 1
        result.append(dict(date=stamp, source=kind, count=count, nearby_anchors=nearby,
                           before=before, after=after, full_window=full, change_in_mean=delta,
                           fleet_support='none' if not n or not full else 'single_pair' if n == 1 else 'multiple'))
    return result


def _civil_summary(pulses):
    """Preserve first warning dates without claiming a carrier identity."""
    if pulses is None:
        return None
    def count(field):
        return {k: sum(r[field][k] for r in pulses) for k in civil.RESOURCES}
    def first(test):
        return next((p['date'] for p in pulses if test(p)), None)
    return dict(months=len(pulses),
                actual_deficit_months=count('actual_deficit'),
                deficit_situation_months=count('deficit'),
                months_with_risk=sum(bool(p['risks']) for p in pulses),
                first_timer=first(lambda p: any(r['unrest_timer'] for r in p['risks'])),
                first_positive_pressure=first(lambda p: any(r['positive_pressure'] is True for r in p['risks'])),
                first_revolt=first(lambda p: p['situations']),
                revolt_months=sum(bool(p['situations']) for p in pulses),
                not_observed=list(civil.NOT_OBSERVED))


def _summarize(data, window, targets):
    frames, fleets, stages, diffs, events, combat, stop, loss, arm, civil_rows = data
    rows = _at_checkpoints(frames, fleets, stages, events, combat, window, targets)
    planets = []
    for prev, curr in zip(frames, frames[1:]):
        n = curr['meta']['colonies'] - prev['meta']['colonies']
        if n:
            planets.append((curr['date'], 'owned_planets_delta', n))
    counts = Counter(e['date'] for e in events if e['kind'] == 'COLONIZED')
    anchors = sorted(planets + [(stamp, 'colonized', n) for stamp, n in counts.items()])
    observed = Counter(e['kind'] for e in events)
    battles = (combat or {}).get('battles', [])
    contact = (combat or {}).get('first_contact_day')
    # Separate repeated monthly states from discrete event observations.
    # Transfer and conquest callbacks may both describe one planet.
    states, discrete = {}, {}
    for ev in events:
        stamp, k = ev['date'], ev['kind']
        if k.startswith('STATE_'):
            state = states.setdefault(k, dict(first=stamp, readings=0))
            state['last'] = stamp
            state['readings'] += 1
        else:
            discrete.setdefault(stamp, Counter())[k] += 1
    drops = []
    for prev, curr in zip(rows, rows[1:]):
        diff = curr['change']
        if diff['mobile_power'] < 0 or diff['owned_planets'] < 0 or (diff['naval_used'] or 0) < 0:
            drops.append(dict(start=prev['date'], end=curr['date'], mobile_power=diff['mobile_power'],
                              naval_used=diff['naval_used'], owned_planets=diff['owned_planets'],
                              war_signal=diff['war_signal'], country_battles=diff['country_battles']))
    evidence = dict(controller_verified=False, policy_effect_verified=False,
                    policy_flag=stages[-1]['policy_active'], sprint_arm=arm,
                    ai_yes=sum(d['is_ai'] is True for d in diffs),
                    ai_no=sum(d['is_ai'] is False for d in diffs),
                    ai_unknown=sum(d['is_ai'] is None for d in diffs),
                    active_difficulty_modifier_seen=any(r['active'] for r in diffs),
                    parity_incomplete=any(r['unknown'] for r in diffs),
                    war_checkpoints=sum(r['at_war'] for r in rows),
                    state_pulses=states,
                    event_days=[dict(date=d, observed=dict(c)) for d, c in discrete.items()],
                    combat_observed=bool(battles or contact is not None or _GROUND.intersection(observed)),
                    ground_or_bombardment_seen=bool(_GROUND.intersection(observed)),
                    crisis_probe=combat is not None,
                    mobile_contact_observed=contact is not None,
                    first_contact=date(contact) if contact is not None else None,
                    country_battles=len(battles), country_battles_lost=sum(not b['won'] for b in battles),
                    ship_casualties=None, replacement_cost=None, attrition_events=dict(observed),
                    country_loss_date=date(loss) if loss is not None else None)
    start, latest = frames[0]['days_passed'], frames[-1]['days_passed']
    length = latest - start
    long = length >= window * 60 and len(rows) >= 3
    coverage = dict(start=date(start), terminal=date(stop), last_month=date(latest),
                    last_checkpoint=rows[-1]['date'], days_observed=length, pulse_count=len(frames)-1,
                    checkpoints=len(rows), window_months=window,
                    sample='longitudinal' if long else 'short',
                    observed_2250_checkpoint=any(r['date'] == date(CRISIS_DAY) for r in rows))
    return dict(coverage=coverage, evidence=evidence, civil=_civil_summary(civil_rows),
                pulse_gaps=_gaps(frames[1:], targets), checkpoints=rows,
                colony_windows=_around(frames, rows, anchors, window, targets), observed_declines=drops,
                limits=['Observational comparisons only. Event windows can overlap.',
                        'Ownership changes include transfers and colonies under development.',
                        'Net rates are snapshots. Research is monthly income, not research speed.',
                        'Fleet changes include upgrades, transfers and rebuilding. No casualty attribution.',
                        'No detected contact or battle does not establish peace or a controller.'])


def analyze_log(text: str, *, plan=None, window: int = 12, targets=None) -> dict:
    """Return a JSON-safe, name-free report. Raise ValueError on incomplete runs.

    targets maps observed resource keys to desired monthly net floors (default 0).
    Pass the matching plan dictionary for schedule and expected-channel checks.
    The caller must still use lab.audit for full provenance verification.
    """
    if type(window) is not int or not 1 <= window <= 2400:
        raise ValueError('Invalid window length')
    if targets is None:
        targets = {}
    if type(targets) is not dict or any(
            k not in observer.RESOURCES or type(v) not in (int, float) or not 0 <= v <= 10**12
            for k, v in targets.items()):
        raise ValueError('Invalid net production targets')
    floors = dict.fromkeys(_CORE, 0) | targets
    try:
        data = _read(text, plan)
        result = _summarize(data, window, floors)
        result['schedule_checked_against_plan'] = plan is not None
        return result
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, AttributeError):
        # The underlying lab decoders may include a rejected raw token.
        raise ValueError('Incomplete or inconsistent laboratory trajectory') from None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('log', type=Path)
    p.add_argument('--plan', type=Path)
    p.add_argument('--window', type=int, default=12)
    p.add_argument('--targets', help='JSON object of target monthly net rates')
    args = p.parse_args()
    try:
        plan = json.loads(args.plan.read_text('utf-8')) if args.plan else None
        targets = json.loads(args.targets) if args.targets else None
        data = analyze_log(args.log.read_text('utf-8-sig'), plan=plan, window=args.window, targets=targets)
        print(json.dumps(data, allow_nan=False, separators=(',', ':')))
    except (OSError, ValueError, RecursionError):
        p.exit(2, 'No report: unreadable, incomplete or inconsistent laboratory evidence.\n')


if __name__ == '__main__':
    main()
