"""Replay the measured campaign months and check each node against full evaluation.

The test policy asks for one additional hull over initial military strength
(two when mobilized). Only idle military hulls in known systems count towards
that reserve. It does not assume every crossing was a reinforcement.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from lab import fleets24, jobs24, queues24, panel17, program, runway18
from . import linked22 as link, replay22
from .month23 import Monthly


def supply(planet):
    # The colony counter can lag the live assignment table. Use the smaller
    # complete group count. Never treat working maintenance drones as idle.
    kinds = planet['by_kind']
    civil = planet['civilian']
    if kinds is None or 'maintenance_drone' in kinds or civil is None:
        return 0
    reported = planet['reported_civilian']
    return (civil if reported is None else min(civil, reported)) // 100


def capacity(row):
    projects = row['queues']['projects']
    occupied = {q['planet_id'] for q in projects or [] if q['queue_type']=='planet'}
    planets = row['jobs']['planets'] or []
    # Choose one colony. Do not pool people and vacancies across worlds.
    options = [(0, 0, 0, 0, -1)]
    for planet in planets:
        people = supply(planet)
        if not people or planet['planet_id'] is None:
            continue
        mine, forge = [min(people, x or 0) for x in planet['jobs'][1:]]
        clear = int(projects is not None and None not in occupied
                    and planet['planet_id'] not in occupied)
        options.append((clear, mine, forge, people, planet['planet_id']))
    # Prefer available job types, then an unoccupied build queue.
    clear, mine, forge, people, planet = max(
        options, key=lambda z: (int(z[1]>0)+int(z[2]>0), z[0], z[3], -z[4]))
    return [people,mine,forge], [clear,clear], planet


def ready(fleet):
    return sum(len(f['ships']) for f in fleet['fleets'].values()
               if f['system'] is not None and f['state']=='move_idle')


def inputs(row, frame, mode, initial):
    raw = replay22.readings(frame)
    # The save is the forecast boundary. Log and file have the same printed
    # date but orders after the logged pulse may already have consumed stock.
    for i, name in enumerate(link.GOODS):
        raw['stock'][i] = round(row['stock'].get(name,0)*1000)
        raw['net'][i] = round(row['net'].get(name,0)*1000)
    jobs, sites, planet = capacity(row)
    reserve = initial + (2 if mode in ('war','mobilize') else 1)
    target = min(2,max(0,reserve-ready(row['fleet'])))
    demand = runway18.CASES['medium'] if mode=='war' else (0,0,0)
    lanes = row['queues']['available']
    # With no measured open lanes we decline to assume a future launch.
    raw.update(jobs=jobs, sites=sites, target=[target], cap=[5]*5,
               yard=[lanes or 0,4,0,65], demand=[round(x*1000) for x in demand])
    return raw, planet


def activity(log,months=120):
    modes = {}
    hooks = Counter()
    for line in log.splitlines():
        if 'SSTWAR19|' in line:
            tag, date, _, mode = line.split('SSTWAR19|',1)[1].strip().split('|')
            if (tag,date) in modes:
                raise ValueError('duplicate mode')
            modes[tag,date] = mode
        if 'SSTFLEET24|' in line:
            date, kind, *_ = line.split('SSTFLEET24|',1)[1].strip().split('|')
            if kind not in ('enter','auto','built') or not 0 <= program.day(date) <= 30*months+1:
                raise ValueError('unexpected fleet event')
            hooks[kind] += 1
    return modes, hooks


def examine(folder, data):
    meta = (folder/'plan.json').read_bytes()
    plan = json.loads(meta)
    report = json.loads((folder/'result.json').read_bytes())
    log = (folder/'logs/game.log').read_bytes()
    index = json.loads((folder/'monthly/index.json').read_bytes())
    months=plan['params']['months']
    if (months not in (120,240) or report['kind']!='game' or report['script_alerts'] or
            report['log_hash']!=sha256(log).hexdigest() or
            data['plan_hash']!=sha256(meta).hexdigest() or data['run']!=plan['run_id'] or
            data['controller']!=report['controller'] or len(data['months'])!=months+1):
        raise ValueError('Invalid profile')
    log = log.decode('utf8',errors='replace')
    panel = panel17.read(log,plan)
    from lab.invest25 import readings
    modes, hooks = activity(readings(log,plan),months)
    stats = Counter()
    events = Counter()
    changed = Counter()
    stocks = Counter()
    counterexamples = []
    initial = {}
    p = link.Planner()
    previous = None
    summaries = []
    for i, snap in enumerate(data['months']):
        date = program.date(i*30)
        expected = index['autosave_'+date+'.sav'] if i else plan['params']['baseline']
        if snap['date'] != date or snap['digest'] != expected or len(snap['rows']) != len(panel):
            raise ValueError('Snapshot pairing failed')
        raw = []
        chosen = {}
        for tag,(who,frames) in panel.items():
            cid = who['country_id']
            r = snap['rows'][str(cid)]
            frame = frames[i]
            if frame['date']!=date or r['fleet']['date']!=date:
                raise ValueError('Snapshot clock drift')
            for k,v in frame['resources'].items():
                if abs(v['net']-r['net'].get(k,0))>0.0001:
                    raise ArithmeticError(('net',i,cid,k))
                if abs(v['stock']-r['stock'].get(k,0))>0.0001:
                    stocks[k] += 1
                    counterexamples.append([i,cid,k,v['stock'],r['stock'].get(k,0)])
            if not i:
                initial[cid] = ready(r['fleet'])
            else:
                a = previous['rows'][str(cid)]
                jobs = jobs24.diff(a['jobs'],r['jobs'])
                queue = queues24.diff(a['queues'],r['queues'])
                fleet = fleets24.diff(a['fleet'],r['fleet'])
                events.update({'fleet_'+k:len(v) for k,v in fleet.items()})
                events['planet_jobs_changed'] += sum(len(z['by_kind'] or {}) for z in jobs['changed'] or [])
                events['new_colonies'] += len(jobs['added'] or [])
                for k in ('appeared','disappeared','changed'):
                    events['projects_'+k] += len(queue[k] or [])
                events['progress_changed'] += sum(bool(z['progress_delta']) for z in queue['changed'] or [])
                events['busy_changed'] += int(bool(queue['busy']))
                events['available_changed'] += int(bool(queue['available']))
            if i == months:
                continue
            mode = modes.get((tag,date),'unobserved')
            x, chosen[cid] = inputs(r,frame,mode,initial[cid])
            raw.append((cid,x))
            stats['no_confirmed_people'] += int(not x['jobs'][0])
            stats['yard_unknown'] += int(r['queues']['available'] is None)
            stats['yard_busy'] += int(bool(r['queues']['busy']))
            stats['active_projects'] += sum(q['state']=='active' for q in r['queues']['projects'] or [])
        previous = snap
        if i == months:
            break
        ids, x = replay22.pack(sorted(raw))
        if not i:
            graph = Monthly(p,ids,x)
        else:
            for name in link.FIELDS:
                changed[name] += int(np.count_nonzero((x[name]!=graph._state[name]).any(1)))
            graph.settle(ids,x)
        stats[graph.mode] += 1
        replay22.check(graph._state,p.full(x))
        for k, cid in enumerate(ids):
            dec = graph.decision(k)
            stats['funded'] += int(dec['funded'])
            if dec['funded']:
                proposal = dec['proposal']
                stats['build'] += int(proposal['build']!='hold')
                stats['move'] += int(proposal['job']!='hold')
                stats['reinforce'] += int(proposal['hulls']>0)
            summaries.append(dict(month=i,country=cid,planet=chosen[cid],**dec))
    return dict(controller=data['controller'], checks=months*len(panel), intervals=months*len(panel),
                stats=dict(stats), changes=dict(changed), events=dict(events), hooks=dict(hooks),
                pulse_stock_differences=dict(stocks), exceptions=counterexamples, proposals=summaries)


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('folder',type=Path)
    cli.add_argument('data',type=Path)
    cli.add_argument('out',type=Path)
    args=cli.parse_args()
    result=examine(args.folder,json.loads(args.data.read_bytes()))
    with args.out.open('x',encoding='utf8') as f:
        json.dump(result,f,allow_nan=False)
    print({k:v for k,v in result.items() if k not in ('proposals','exceptions')})
