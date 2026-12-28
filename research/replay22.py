"""Read-only 4.6.2 portfolio parity. No private examples are shipped."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median
from time import perf_counter
import numpy as np
from lab import lanes21, panel17, staffing18, runway18
from . import linked22 as l
from .propagate22 import Board
from .month23 import Monthly


def readings(frame):
    """No interpolation from a later save. Missing quotes disable that side."""
    account=frame['resources']
    market=frame['prices']
    def milli(x):
        return round(x*1000)
    return dict(stock=[milli(account[k]['stock']) for k in l.GOODS],
                net=[milli(account[k]['net']) for k in l.GOODS],
                buy=[milli(market[k]['buy'] or 0) for k in l.GOODS[:5]],
                sell=[milli(market[k]['sell'] or 0) for k in l.GOODS[:5]])


def observations(profiles):
    """One snapshot-constrained opening and a separate fixed-assumption sweep."""
    rows=[]
    opening=[]
    modes=Counter()
    arms=set()
    for path in profiles:
        result=json.loads((path/'result.json').read_bytes())
        plan=json.loads((path/'plan.json').read_bytes())
        raw=(path/'logs/game.log').read_bytes()
        if (result['run_id']!=plan['run_id'] or result['build']!='4.6.2'
                or result['kind']!='game' or result['script_alerts']
                or hashlib.sha256(raw).hexdigest()!=result['log_hash']
                or result['baseline']!=plan['params']['baseline']):
            raise ValueError('Invalid live profile')
        if not arms:
            baseline=result['baseline']
            save=path/'save games/lab/seed.sav'
            jobs=staffing18.snapshot(save)
            if jobs['sha256']!=baseline:
                raise ValueError('Wrong opening')
            observed={v['country_id']:v for v in jobs['countries']}
            yards=lanes21.read(save,by_country=True)[1]
        if result['baseline']!=baseline or result['controller'] in arms:
            raise ValueError('Unpaired input')
        log=raw.decode('utf8',errors='replace')
        tags={}
        for line in log.splitlines():
            if 'SSTWAR19|' in line:
                unit,date,_,mode=line.split('SSTWAR19|',1)[1].strip().split('|')
                if (unit,date) in tags:
                    raise ValueError('Duplicate monthly mode')
                tags[unit,date]=mode
        panel=panel17.read(log,plan)
        for key,(who,frames) in panel.items():
            cid=who['country_id']
            for i,frame in enumerate(frames[:-1]):
                if frame['days_passed']!=30*i:
                    raise ValueError('Missing month')
                mode=tags.get((key,frame['date']),'unobserved')
                modes[mode]+=1
                # A controlled screening environment, not inferred permissions.
                threat=mode in ('war','mobilize')
                extra=runway18.CASES['medium'] if mode=='war' else (0,0,0)
                item=dict(**readings(frame),cap=[5]*5,jobs=[2,1,1],
                          sites=[1,1],yard=[1,4,14,65],
                          demand=[round(x*1000) for x in extra],target=[2 if threat else 1])
                rows.append(((result['controller'],i,cid),item))
                if not arms and not i:
                    # Only the original opening has a synchronized labor snapshot.
                    # Civilian conversion, building sites and queue availability
                    # remain conditional; exclude cross-world vacancy borrowing.
                    capital=observed[cid]['capital']
                    slots=capital['vacancies_by_job']
                    groups=capital['civilian']//100
                    mine=sum(slots.get(k,0) for k in ('miner','mining_drone'))//100
                    forge=sum(slots.get(k,0) for k in ('foundry','fabricator'))//100
                    opening.append((cid,dict(item,jobs=[groups,mine,forge],
                                   yard=[len(yards[cid][0]),4,14,65])))
        arms.add(result['controller'])
    if arms!={'native','rule18','gpu18'}:
        raise ValueError("Expected three controllers")
    return rows,opening,dict(modes)


def pack(rows):
    ids=[row[0] for row in rows]
    return ids,{k:np.asarray([r[k] for _,r in rows],dtype=np.int64) for k in l.FIELDS}


def shock(data,mask,case):
    raw={key:v.copy() for key,v in data.items()}
    if case=='quote':
        for key in ('buy','sell'):
            raw[key][mask,3]=raw[key][mask,3]*3//2
    elif case=='labor':
        raw['jobs'][mask,0]=0
    elif case=='construction':
        raw['sites'][mask]=0
    elif case=='reinforce':
        raw['yard'][mask,0]=0
    elif case=='war':
        raw['target'][mask]=2
        raw['demand'][mask]=[20000,20000,0]
    elif case=='coupled':
        raw['stock'][mask,3]//=2
        raw['jobs'][mask,0]=1
        raw['sites'][mask,1]=0
        raw['yard'][mask,2]=125
        raw['net'][mask,0]-=5000
        raw['demand'][mask]=[10000,10000,0]
        raw['target'][mask]=2
        raw['buy'][mask,3]*=2
    else:
        raise ValueError(case)
    return raw


def check(state,expected):
    if set(state)!=set(expected):
        raise ArithmeticError('Incomplete graph')
    for k in state:
        if state[k].dtype!=expected[k].dtype or not np.array_equal(state[k],expected[k]):
            raise ArithmeticError('Stale '+k)


def actions(state):
    row=np.arange(len(state['choice']))
    ix=state['choice']
    p=np.array(l.PLANS)[ix]
    ok=state['runway'][row,ix,0]==25
    result=np.column_stack((p,state['orders'][row,ix,:10]))
    result[~ok]=-1
    return result


def scope_check(rows):
    """Market groups here are controlled shocks on an arm/date, not measured memberships."""
    buckets={}
    for key,item in rows:
        buckets.setdefault(key[:2],[]).append((key,item))
    groups={g:pack(items) for g,items in buckets.items()}
    board=Board(groups)
    p=l.Planner()
    key=rows[0][0]
    regional=key[:2]
    other=next(g for g in buckets if g!=regional)
    other_key=buckets[other][0][0]
    cases=[
        ('local',{key:{'jobs':[0,0,0]}},[]),
        ('regional',{},[(regional,'buy','alloys',8100),(regional,'sell','alloys',4400)]),
        ('global',{},[(None,'buy','minerals',2090)]),
        ('mixed',{other_key:{'target':[2],'yard':[0,4,0,45],'demand':[15000,6000,0]},
                  key:{'sites':[0,0]}},[(regional,'sell','alloys',1200)])]
    result={}
    for i,(name,changes,quotes) in enumerate(cases):
        rev,counts=board.apply(i,changes=changes,quotes=quotes)
        affected=0
        for g,(ids,raw) in groups.items():
            for j,uid in enumerate(ids):
                for field,value in changes.get(uid,{}).items():
                    raw[field][j]=value
                for group,side,good,value in quotes:
                    col=l.GOODS.index(good)
                    if group in (None,g) and raw[side][j,col]:
                        raw[side][j,col]=value
            check(board._groups[g]._state,p.full(raw))
            if g in counts:
                affected+=len(ids)
        result[name]=dict(revision=rev,groups=len(counts),group_rows=affected,
                          recomputed={node:sum(v[node] for v in counts.values()) for node in l.DEPS})
    return result


def benchmark(profiles):
    rows,opening,modes=observations(profiles)
    p=l.Planner()
    ids,base=pack(rows)
    if len(set(ids))!=len(rows):
        raise ValueError('Duplicate identity')
    # Sequential transitions include actual simultaneous changes to multiple fields.
    monthly={}
    for (arm,month,cid),v in rows:
        monthly.setdefault((arm,month),[]).append((cid,v))
    transitions=Counter()
    for arm in sorted({a for a,_ in monthly}):
        cache=None
        for _,group in sorted((m,g) for (a,m),g in monthly.items() if a==arm):
            who,frame=pack(sorted(group))
            if cache is None:
                cache=Monthly(p,who,frame)
            else:
                cache.settle(who,frame)
            transitions[cache.mode]+=1
            check(cache._state,p.full(frame))
    oi,ox=pack(opening)
    opening_cache=l.Cache(p,oi,ox)
    opening_cache.update(oi,shock(ox,np.ones(len(oi),bool),'war'))
    check(opening_cache._state,p.full(shock(ox,np.ones(len(oi),bool),'war')))
    cache=l.Cache(p,ids,base)
    reference=actions(cache._state)
    initial_gap=cache._state['runway'][np.arange(len(rows)),cache._state['choice'],0]
    tests={}
    # Historical rows remain independent. No future month's output feeds an earlier one.
    for case in ('quote','labor','construction','reinforce','war','coupled'):
        mask=np.array([True if case=='quote' else (i%10==0) for i in range(len(ids))])
        variant=shock(base,mask,case)
        times={'full':[],'incremental':[]}
        for j in range(6):
            # Alternate changed and restored states; verify both directions.
            target=variant if j%2==0 else base
            for fn in list(times)[::1 if j in (0,2,5) else -1]:
                t=perf_counter()
                if fn=='full':
                    truth=p.full(target)
                else:
                    counts=cache.update(ids,target)
                elapsed=perf_counter()-t
                if j>=2:
                    times[fn].append(elapsed)
            check(cache._state,truth)
            changes=actions(truth)!=reference
            if j==0:
                if changes[~mask].any():
                    raise ArithmeticError('Unexpected cross-country effect')
                tests[case]=dict(rows=int(mask.sum()),nodes=counts,
                    choices=int(changes.any(1).sum()),
                    affected=[int(z.sum()) for z in (changes[:,0],changes[:,1],
                         changes[:,2],changes[:,3:].any(1),
                         truth['runway'][np.arange(len(rows)),truth['choice'],0]!=initial_gap)])
            elif j%2 and changes.any():
                raise ArithmeticError('Rollback failed')
        tests[case].update(median_ms={k:median(v)*1000 for k,v in times.items()},times=times)
    return dict(n=len(rows),opening=len(oi),modes=modes,transitions=transitions,scope=scope_check(rows),
                funded=int((reference[:,0]>=0).sum()),tests=tests)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('profiles',type=Path,nargs=3)
    print(json.dumps(benchmark(parser.parse_args().profiles),allow_nan=False))
