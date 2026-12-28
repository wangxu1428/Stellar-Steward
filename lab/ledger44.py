"""Reconcile recorded lab interventions. Never pass settled income to the forecasting model."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

from . import observer, program, reconcile
from .bridge44 import SCALE, require, units


def schedule(script,commands):
    """Only handle the lab's generated, direct, fixed-amount ssprobe events."""
    events={}
    chunks=re.split(r'^country_event = \{\n',script.replace('\r\n','\n'),flags=re.M)
    require(chunks[0].strip()=='namespace = ssprobe','unrecognized probe file')
    for chunk in chunks[1:]:
        key=re.match(r' id = (ssprobe\.\d+)\b',chunk)
        require(key and key[1] not in events,'missing or duplicate probe')
        edits=events[key[1]]=[]
        if 'add_resource' not in chunk:
            continue
        direct=re.search(r'\n immediate = \{\s*(?:add_modifier = \{[^{}]*\}\s*|'
                         r'remove_modifier = \w+\s*)?add_resource = \{([^{}]+)\}',chunk)
        require(direct and chunk.count('add_resource')==1,'unsupported effect')
        fields=direct[1].split()
        require(fields and len(fields)%3==0,'unsupported amount')
        for i in range(0,len(fields),3):
            resource,eq,amount=fields[i:i+3]
            require(resource in observer.RESOURCES and eq=='=' and
                    resource not in {k for k,_ in edits},'ambiguous resource')
            edits.append((resource,units(amount)))
    result=[]
    for line in commands.splitlines():
        m=re.fullmatch(r'(\d{4}\.\d\d\.\d\d) = "(.+)"',line)
        require(m,'unexpected command')
        day=program.day(m[1])
        if m[2] in ('event sstlab.2','event sstlab.3','event sstlab.4','event sstlab.5',
                    'save sstlab_final','game_paused true'):
            continue
        key=m[2].removeprefix('event ')
        require(key in events and m[2]=='event '+key,'unknown event')
        for resource,value in events[key]:
            require(not m[1].endswith('.01'),'ambiguous pulse day')
            result.append((day,key,resource,value))
    require(result==sorted(result,key=lambda row:row[0]),'unordered intervention calendar')
    return result


def settle(opening,edits,flow):
    stock=opening
    for _,_,value in edits:
        stock=max(0,stock+value)
    return max(0,stock+flow)


def audit(profile,report):
    def read(name):
        return (profile/name).read_bytes()
    raw=read('logs/game.log')
    cmd=read('commands_at_date.txt')
    script=read('mod/stellar_steward_observer/events/ssprobe.txt')
    tag=profile.name
    require(tag==report['tag'] and hashlib.sha256(raw).hexdigest()==report['log_sha256'],'wrong trace')
    frames=reconcile.validate_snapshots(observer.parse_log(raw.decode('utf8'),tag),tag)
    expected=report['predictions']
    require(len(frames)>1 and [f['date'] for f in frames]==[p['date'] for p in expected],'dates changed')
    edits=schedule(script.decode('utf-8-sig'),cmd.decode('utf-8-sig'))
    changes=defaultdict(list)
    for day,key,resource,value in edits:
        require(frames[0]['days_passed']<day<frames[-1]['days_passed'],'outside experiment')
        changes[day//30,resource].append((day,key,value))
    rows=[]
    misses=checked=used=0
    for i,(before,after) in enumerate(zip(frames,frames[1:])):
        start=before['days_passed']
        require(start%30==0 and after['days_passed']==start+30,'nonmonthly sample')
        for key in observer.RESOURCES:
            moves=changes.get((start//30,key),[])
            used+=len(moves)
            a=units(before['resources'][key]['stock'])
            b=units(after['resources'][key]['stock'])
            projected=settle(a,moves,units(expected[i]['next_flow'][key]))
            misses+=int(projected!=b)
            checked+=1
            # Separate retrospective identity test. This flow was unavailable at prediction time.
            net=units(after['resources'][key]['net'])
            actual=settle(a,moves,net)
            if moves or b!=a+net:
                rows.append(dict(date=after['date'],resource=key,scheduled=moves,
                                 outside_net=(b-a-net)/SCALE,unreconciled=(b-actual)/SCALE,
                                 floor_only_match=b==max(0,a+net)))
    require(used==len(edits) and checked==report['stock_checks'],'coverage mismatch')
    return dict(tag=tag,checked=checked,edits=used,
                sources=[hashlib.sha256(x).hexdigest() for x in (raw,cmd,script)],
                bounded_forecast_misses=len(report['bounded_misses']),scheduled_forecast_misses=misses,
                unexplained=sum(r['unreconciled']!=0 for r in rows),rows=rows)


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('matrix',type=Path)
    cli.add_argument('profiles',type=Path,nargs='+')
    args=cli.parse_args()
    reports=json.loads(args.matrix.read_bytes())
    traces=[audit(p,q) for p,q in zip(args.profiles,reports,strict=True)]
    require(len({r['sources'][0] for r in traces})==len(traces),'duplicate trace')
    totals={k:sum(t[k] for t in traces) for k in ('checked','edits','bounded_forecast_misses',
            'scheduled_forecast_misses','unexplained')}
    totals['stock_gate']='blocked' if totals['scheduled_forecast_misses'] or totals['unexplained'] else 'pass'
    print(json.dumps(dict(totals=totals,traces=traces),indent=2))
    if totals['stock_gate']=='blocked':
        raise SystemExit(1)


if __name__=='__main__':
    main()
