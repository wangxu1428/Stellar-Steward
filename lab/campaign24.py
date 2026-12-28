"""Paired campaigns with monthly archives. Run locally on a prepared lab node."""
import argparse
import json
from pathlib import Path
from . import runner, paired18, months24, verify24
from research import actual24


def write(path, data):
    with path.open('x', encoding='utf8') as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False)


def compare(profiles, out, workers=4):
    """Audit before decoding. Recompute from the sealed snapshots in this call."""
    names = ('native','rule18','gpu18')
    if len(profiles)!=len(names):
        raise ValueError('Supply exactly one campaign per controller')
    out.mkdir(parents=True,exist_ok=False)
    paths = [runner.local(path,directory=True) for path in profiles]
    arms = {k:paired18.verify(path,k,separate_close=True)
            for k,path in zip(names,paths,strict=True)}
    report = paired18.compare(arms)
    if report['terminal_save']!=runner.program.date(report['months']*30):
        raise ValueError('Expected monthly campaigns')
    write(out/'outcomes.json',report)
    forecasts=verify24.verify(paths)
    write(out/'forecast.json',forecasts)
    if report['months']==240:
        from . import calibrate25,ledger25
        write(out/'calibration.json',calibrate25.freeze(forecasts))
    summaries = {}
    for name,path in zip(names,paths,strict=True):
        decoded = out/(name+'-months.json')
        months24.extract(path,decoded,workers)
        data=json.loads(decoded.read_bytes())
        result = actual24.examine(path,data)
        if report['months']==240:
            from research import progress25
            timings=progress25.evaluate(data)
            write(out/(name+'-construction.json'),timings)
            result['construction']=timings['stats']
            evidence=ledger25.review(path,data)
            evidence['reminders']=calibrate25.reminders(evidence['rows'])
            write(out/(name+'-investments.json'),evidence)
            result['investment']=evidence['stats']
        write(out/(name+'-proposals.json'),result.pop('proposals'))
        summaries[name] = result
    write(out/'checks.json',summaries)
    return summaries


def run(node, baseline, prefix, replicate=0, months=120):
    if not all(runner.program._ID.fullmatch(prefix+t) for t in 'nrg'):
        raise ValueError('Invalid run prefix')
    profiles = [node/'profiles'/(prefix+t) for t in 'nrg']
    if any(p.exists() for p in profiles):
        raise ValueError('Use a fresh prefix. Previous evidence is immutable.')
    for k,path in zip(('native','rule18','gpu18'),profiles,strict=True):
        params = dict(controller=k,random='saved',months=months,
                      baseline=baseline,replicate=replicate)
        runner.execute(node,'campaign',params,tag=path.name,monthly=True)
    return profiles


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--profiles',type=Path,nargs=3)
    source.add_argument('--baseline')
    parser.add_argument('--node',type=Path)
    parser.add_argument('--prefix')
    parser.add_argument('--months',type=int,choices=(120,240),default=120)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--workers',type=int,default=4)
    args = parser.parse_args()
    if args.out.exists() or args.workers<1:
        parser.error('Expected a new output directory and positive workers')
    if args.baseline and not (args.node and args.prefix):
        parser.error('A new run requires an installed node and a new prefix')
    profiles = args.profiles or run(args.node,args.baseline,args.prefix,months=args.months)
    print(json.dumps(compare(profiles,args.out,args.workers),allow_nan=False))
