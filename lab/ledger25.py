"""Compare flagged investment advice with independent save observations.

The country selects before the same-day autosave. Day zero has only an
unmodified seed. Never project that seed's unmarked planets into receipts.
"""
from collections import Counter
import json
from . import invest25, panel17, program
from research.invest25 import JOBS, BUILD, OPTIONS


def _assigned(planet,role):
    jobs=planet['by_kind']
    if jobs is None:
        return None
    return sum(jobs.get(k,{}).get('assigned',0) for k in JOBS[role])


def _queue(row,dest,building):
    if row['queues']['projects'] is None:
        return None
    return {p['id'] for p in row['queues']['projects']
            if p['planet_id']==dest and p['subject']==building and p['queue_type']=='planet'}


def _match(row,name):
    flags=row['investment']['flags']
    required=[] if name=='hold' else ['sst25_taken',name]
    if sorted(flags)!=sorted(required):
        raise ValueError(('Decision/save mismatch',name,flags))
    planets=row['jobs']['planets'] or []
    destinations=[p for p in planets if name in p['intent']]
    sources=[p for p in planets if 'sst25_source' in p['intent']]
    expected=int(name!='hold')+int(name.endswith('_cross'))
    if (len(destinations)!=int(name!='hold') or len(sources)!=int(name.endswith('_cross'))
            or sum(len(p['intent']) for p in planets)!=expected
            or sources and sources[0] in destinations):
        raise ValueError(('Wrong endpoints',name,[p['intent'] for p in planets]))
    return (destinations or [None])[0],(sources or [None])[0]


def review(path,archive):
    from . import paired18
    plan=json.loads((path/'plan.json').read_bytes())
    roster=panel17.entries(plan['run_id'],plan['panel'])
    log=(path/'logs/game.log').read_text('utf8',errors='replace')
    log=invest25.readings(log,plan)
    timeline={k:{} for k in roster} if plan.get('decisions') else {}
    moves=Counter()
    for line in log.splitlines():
        if 'SSTTRACE|' in line:
            key,date,kind,*_=line.split('SSTTRACE|')[1].strip().split('|')
            if kind=='move':
                moves[key,program.day(date)//30]+=1
        if 'SSTWAR19|' in line:
            key,date,focus,_=line.split('SSTWAR19|')[1].strip().split('|')
            if date in timeline[key]:
                raise ValueError('Duplicate mode')
            timeline[key][date]=focus
    dates=[program.date(i*30) for i in range(240)]
    if any(list(x)!=dates for x in timeline.values()):
        raise ValueError('Missing mode')
    choices=invest25.receipts(log,timeline)
    months=archive['months']
    if len(months)!=241 or archive['run']!=plan['run_id']:
        raise ValueError('Wrong investment archive')
    result=Counter()
    details=[]
    cases=set()
    observed=set()
    for key,who in roster.items():
        cid=str(who['country_id'])
        history=[m['rows'][cid] for m in months]
        projects={}
        for i,row in enumerate(history):
            if months[i]['date']!=program.date(i*30):
                raise ValueError('Archive date mismatch')
            planets={p['planet_id']:p for p in row['jobs']['planets'] or []}
            result['science_sum']+=sum(row['net'].get(k,0) for k in paired18.SCIENCE) if i else 0
            for b in BUILD.values():
                for dest in planets:
                    for qid in _queue(row,dest,b) or ():
                        projects.setdefault((dest,b,qid),i)
            if i==240:
                continue
            name,gain,payback=choices.get(key,{}).get(dates[i],('hold',0,0))
            if timeline:
                result[name]+=1
            if not i:
                if timeline and name!='hold':
                    result['opening_unlocated']+=1
                continue
            dest,source=_match(row,name)
            if timeline:
                result['flags_verified']+=1
            if not dest:
                continue
            role,action=next(o for o in OPTIONS if invest25.flag(*o)==name)
            pid=dest['planet_id']
            sid=source['planet_id'] if source else None
            case=(cid,pid,sid,name)
            cases.add(case)
            nxt=history[i+1]
            next_planets={p['planet_id']:p for p in nxt['jobs']['planets'] or []}
            target=next_planets.get(pid)
            entry=dict(country=cid,month=i,date=dates[i],destination=pid,source=sid,
                       choice=name,scenario_surplus=gain/4,break_even=payback)
            details.append(entry)
            if target is None:
                result['lost_target']+=1
                continue
            if action=='build':
                b=BUILD[role]
                old,new=_queue(row,pid,b),_queue(nxt,pid,b)
                if old is not None and new is not None:
                    result['queue_checked']+=1
                    entry['new_queue']=sorted(new-old)
                    for qid in new-old:
                        observed.add((cid,pid,b,qid))
                if dest['sites'] is not None and target['sites'] is not None:
                    entry['installed_delta']=target['sites'][b]-dest['sites'][b]
            else:
                entry['empire_moves']=moves[key,i]
                start,end=_assigned(dest,role),_assigned(target,role)
                if None not in (start,end):
                    entry['job_delta']=end-start
                    result[action+'_job_up']+=int(end>start)
                    if action=='cross' and sid in next_planets:
                        a=source['civilian']
                        b=next_planets[sid]['civilian']
                        if None not in (a,b):
                            entry['origin_civilian_delta']=b-a
                            result['cross_directional']+=int(end>start and b<a)
                            result['cross_with_move_hook']+=int(end>start and b<a and moves[key,i]>0)
            focus={t for t,r in invest25.TARGETS.items() if r==role}
            offered=set(row['investment']['cards']) & focus
            started=set(nxt['investment']['active'])-set(row['investment']['active'])
            entry['offered']=sorted(offered)
            entry['started']=sorted(started & offered)
            result['aligned_card_months']+=int(bool(offered))
            result['aligned_starts']+=int(bool(entry['started']))
        result['tracked_projects']+=len(projects)
        for d,b,q in projects:
            start=projects[d,b,q]
            if not start:
                continue
            prior={p['planet_id']:p for p in history[start-1]['jobs']['planets'] or []}.get(d)
            if not prior or prior['sites'] is None:
                continue
            for snap in history[start:]:
                p=next((p for p in snap['jobs']['planets'] or [] if p['planet_id']==d),None)
                if not p or p['sites'] is None:
                    break
                if p['sites'][b]>prior['sites'][b]:
                    result['installation_after_queue']+=1
                    result['installation_after_match']+=int((cid,d,b,q) in observed)
                    break
    result['unique_targets']=len(cases)
    result['new_queue_matches']=len(observed)
    return dict(stats=dict(result),rows=details)
