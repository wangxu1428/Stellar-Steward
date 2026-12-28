"""Windowed Stellaris game timer analysis. Never add nested Micro/Day/Week samples."""
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import median

from .program import day, date


def daily(lines):
    for line in lines:
        parts=line.split()
        if len(parts)<2 or parts[1]!='Day':
            continue
        if len(parts)!=3:
            raise ValueError('invalid Day row')
        stamp=day(parts[0])
        sec=float(parts[2])
        if not math.isfinite(sec) or sec<=0:
            raise ValueError('invalid duration')
        yield stamp,sec*1000


def timing(lines,first,stop):
    """Half-open window of engine Day records. Keep all slow samples."""
    lo,hi=day(first),day(stop)
    if hi<=lo:
        raise ValueError('empty timing interval')
    samples=[]
    for stamp,ms in daily(lines):
        if lo<=stamp<hi:
            if stamp!=lo+len(samples):
                raise ValueError('missing, unordered or duplicated Day')
            samples.append(ms)
    if len(samples)!=hi-lo:
        raise ValueError('incomplete interval')
    return summary(samples,lo)


def summary(samples,lo):
    ordered=sorted(samples)
    by_day={str(i+1):median(values) for i in range(30) if (values:=samples[(i-lo)%30::30])}
    return dict(first=date(lo),stop=date(lo+len(samples)),count=len(samples),mean_ms=math.fsum(samples)/len(samples),
                median_ms=median(samples),p95_ms=ordered[math.ceil(len(samples)*.95)-1],
                max_ms=max(samples),month_first_ms=samples[-lo%30::30],median_by_calendar_day_ms=by_day)


def profile_timing(profile,plan):
    """Collect after exit only. Truncated endpoints are common, never fill gaps."""
    report=dict(run_id=plan['run_id'],source='engine Day',planned_days=plan['stop']-plan['start'],
                baseline=plan['params']['baseline'],controller=plan['params']['controller'],
                monthly=bool(plan.get('monthly_capture')),count=0)
    files=list((profile/'logs').glob('gametimer_*.tsv'))
    if len(files)!=1:
        return dict(report,status='ambiguous' if files else 'missing')
    raw=files[0].read_bytes()
    report.update(timer_sha256=sha256(raw).hexdigest())
    rows=list(daily(raw.decode('utf-8-sig').splitlines()))
    if not rows:
        return dict(report,status='empty')
    start=rows[0][0]
    if any(k!=start+i for i,(k,_) in enumerate(rows)):
        return dict(report,status='discontinuous')
    if start<plan['start'] or rows[-1][0]>plan['stop']+1:
        return dict(report,status='out_of_range')
    # The scheduled final day and pause command are outside the comparison window.
    values=[ms for k,ms in rows if k<plan['stop']]
    if not values:
        return dict(report,status='empty')
    report.update(summary(values,start))
    return dict(report,status='complete' if len(values)==report['planned_days'] else 'partial',
                missing_front=start-plan['start'],missing_back=plan['stop']-start-len(values))


def collect(profile,plan):
    try:
        return profile_timing(profile,plan)
    except (OSError,ValueError) as exc:
        return dict(status='unreadable',error=type(exc).__name__,count=0)


def fingerprint(state):
    """Compare exact bytes including RNG state. Report section digests for diagnosis."""
    if not state.startswith(b'version='):
        raise ValueError('missing game state')
    def field(name,pattern):
        matches=re.findall(rb'^'+name+rb'=('+pattern+rb')\r?$',state,re.M)
        if len(matches)!=1:
            raise ValueError('expected one '+name.decode())
        return matches[0].decode()
    date=field(b'date',rb'"\d{4}\.\d\d\.\d\d"').strip('"')
    day(date)
    sections={}
    for key in ('country','ships','fleet','colony','pop_jobs','pop_groups'):
        token=b'\n'+key.encode()+b'=\n{\n'
        start=state.index(token)+len(token)
        end=state.index(b'\n}',start)
        if state.find(token,start)>=0:
            raise ValueError('duplicate section')
        sections[key]=sha256(state[start:end]).hexdigest()
    return dict(date=date,random_seed=field(b'random_seed',rb'\d+'),
                random_count=field(b'random_count',rb'\d+'),sections=sections,
                gamestate=sha256(state).hexdigest())


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser()
    cli.add_argument('profiles',nargs='+',type=Path)
    args=cli.parse_args()
    print(json.dumps([collect(p,json.loads((p/'plan.json').read_bytes())) for p in args.profiles],indent=2))
