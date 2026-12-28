"""Exact discrete-time scheduling of follow-ups to recorded game events.

Ship-built hooks may include nonmilitary ships. They supply observed timestamps
of work, never proof that a reinforcement was ordered or reached its target.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from . import actions19, panel17, program, progress


class Clock:
    """One timeline, one current generation per slot. Edits precede settlement.

    Assign separate slots to independent tasks. Tokens are local to this clock.
    Always pass the returned token when replacing or canceling a live task.
    """
    def __init__(self):
        self.tick = self.serial = 0
        self.live = {}
        self.calendar = {}

    def schedule(self, slot, due, payload, previous=None):
        if type(due) is not int or due < self.tick:
            raise ValueError("invalid deadline")
        if previous is not None:
            self.cancel(slot, previous)
        elif slot in self.live:
            raise ValueError("slot occupied")
        self.serial += 1
        token = self.serial
        self.live[slot] = (token, due)
        self.calendar.setdefault(due, {})[slot] = (due, slot, token, payload)
        return token

    def cancel(self, slot, token):
        current = self.live.get(slot)
        if current is None or type(token) is not int or current[0] != token:
            raise ValueError("stale generation")
        _, due = self.live.pop(slot)
        bucket = self.calendar[due]
        del bucket[slot]
        if not bucket:
            del self.calendar[due]

    def settle(self):
        """Advance exactly one tick. Simultaneous events follow registration order."""
        batch = self.calendar.pop(self.tick, None)
        self.tick += 1
        if not batch:
            return ()
        for slot in batch:
            del self.live[slot]
        return tuple(batch.values())


def recorded(profiles):
    streams = {}
    baselines = set()
    for path in profiles:
        plan = json.loads((path / 'plan.json').read_bytes())
        result = json.loads((path / 'result.json').read_bytes())
        raw = (path / 'logs/game.log').read_bytes()
        tag, arm = plan['run_id'], result['controller']
        if (tag != result['run_id'] or result['kind'] != 'game' or result['build'] != '4.6.2'
                or result['script_alerts'] or sha256(raw).hexdigest() != result['log_hash']
                or result['baseline'] != plan['params']['baseline'] or arm in streams
                or arm != plan['params']['controller'] or (plan['start'], plan['stop']) != (0, 3600)):
            raise ValueError("invalid campaign")
        baselines.add(result['baseline'])
        text = raw.decode('utf8', errors='replace')
        expected = actions19.summarize(text, plan)
        roster = panel17.entries(tag, plan['panel'])
        events = []
        for line in text.splitlines():
            if 'SSTTRACE|' in line:
                key, stamp, kind, *_ = line.partition('SSTTRACE|')[2].strip().split('|')
                if kind == 'delivery':
                    events.append((program.day(stamp), 'delivery', roster[key]['country_id']))
        counts = Counter(owner for _, _, owner in events)
        if any(counts[k] != row['delivery'] for k, row in expected.items()):
            raise ValueError("delivery count mismatch")
        series = progress.parse_progress_series(text, tag)
        if not series or program.day(series[-1]['date']) != 3600:
            raise ValueError("missing final checkpoint")
        # Progress hooks cover the observed country only. Don't duplicate
        # its ship-built events, which are already included in SSTTRACE.
        for frame in series:
            for event in frame['events']:
                if event['kind'] in ('building_complete', 'district_complete'):
                    events.append((program.day(event['date']), event['kind'], event['subject']))
        streams[arm] = sorted(events, key=lambda e: e[0])
    if len(baselines) != 1 or set(streams) != {'native', 'rule18', 'gpu18'}:
        raise ValueError("expected matched controllers")
    return streams


def timeline(events, period, transit=65):
    """Observe and settle at the first checkpoint on or after each date."""
    def checkpoint(day):
        return (day + period - 1) // period

    # Drain outstanding work beyond the final log. No future event is
    # available to either scheduler before its recorded trigger.
    buckets = [[] for _ in range(checkpoint(3601 + max(transit, 30)) + 1)]
    for slot, event in enumerate(events):
        day, kind, _ = event
        due = day + transit if kind == 'delivery' else (day // 30 + 1) * 30
        buckets[checkpoint(day)].append((slot, checkpoint(due), event))
    return buckets


def scan(buckets):
    pending = {}
    emitted = []
    token = 0
    for now, batch in enumerate(buckets):
        for slot, due, event in batch:
            token += 1
            pending[slot] = (due, slot, token, event)
        if not pending:
            continue
        ready = [row for row in pending.values() if row[0] <= now]
        if ready:
            for row in ready:
                del pending[row[1]]
            emitted.append((now, tuple(ready)))
    return emitted


def wake(buckets):
    clock = Clock()
    emitted = []
    for now, batch in enumerate(buckets):
        for entry in batch:
            clock.schedule(*entry)
        ready = clock.settle()
        if ready:
            emitted.append((now, ready))
    if clock.live or clock.calendar:
        raise ArithmeticError("undrained clock")
    return emitted


def compare(inputs, loops=8):
    expected = [scan(x) for x in inputs]
    count = sum(len(batch) for data in inputs for batch in data)
    if not count or sum(len(b) for rows in expected for _, b in rows) != count:
        raise ValueError("empty or incomplete trace")
    samples = {'scan': [], 'wake': []}
    for i in range(12):
        for fn in ((scan, wake) if i % 2 == 0 else (wake, scan)):
            start = perf_counter_ns()
            for _ in range(loops):
                result = [fn(x) for x in inputs]
            elapsed = (perf_counter_ns() - start) / (loops * 1e6)
            if result != expected:
                raise ArithmeticError("wrong date, identity or order")
            if i >= 2:
                samples[fn.__name__].append(elapsed)
    times = {k: median(v) for k, v in samples.items()}
    return dict(median_ms=times, ratio=times['scan'] / times['wake'], samples_ms=samples,
                ticks=sum(map(len, inputs)), emitted=count)


def benchmark(profiles):
    streams = recorded(profiles)
    counts = {arm: dict(Counter(e[1] for e in events)) for arm, events in streams.items()}
    tests = {}
    for name, period, delay in [('daily', 1, 65), ('monthly', 30, 65), ('immediate', 30, 0)]:
        tests[name] = compare([timeline(events, period, delay) for events in streams.values()])
    return dict(observed_hooks=counts, tests=tests, warmups=2, repeats=10, loops=8,
                assumptions="Ship hook +65 days (0 in immediate), construction next settlement. "
                            "Schedules are derived. No observed start or fleet arrival inferred.")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('profiles', type=Path, nargs=3)
    print(json.dumps(benchmark(parser.parse_args().profiles), indent=2, allow_nan=False))
