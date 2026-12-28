"""Read-only WDRSJ economy reader and independent Stellaris log replay."""
import argparse
from decimal import Decimal, ROUND_CEILING
import hashlib
import json
from pathlib import Path
import re
import subprocess

from . import forecast18, observer, program, reconcile
from research.deficit29 import RESOURCES as DEFICITS, Pulse, delta
from research.receipts44 import OriginalOrder

BUILD='M5.6-p0-20261228.1'
SCALE=100000
BINDING=dict(session_id='sp-44-1-1',player_id='observer-sp-44-1-1-0-1',country_id=0)
FIELDS={'stock':'stockpile','net':'monthly_net','revenue':'monthly_income','expenses':'monthly_expense'}


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def units(value):
    require(type(value) in (float,int,str,Decimal),'invalid amount')
    if type(value) is str:
        require(re.fullmatch(r'-?\d{1,15}(?:\.\d{1,5})?',value),'invalid numeric text')
    scaled=Decimal(str(value))*SCALE
    require(scaled.is_finite() and scaled==scaled.to_integral_value() and abs(scaled)<2**63,'invalid fixed point')
    return int(scaled)


def packet(frame,index):
    """Represent the observer's measured resource subset. Do not invent market orders."""
    rows=[]
    for key,r in frame['resources'].items():
        rows.append(dict(resource_key=key,stockpile_raw=str(units(r['stock'])),
                         **{dst:r[src] for src,dst in FIELDS.items()}))
    return dict(date=frame['date'],revision=index,data=dict(
        country_id=BINDING['country_id'],empire_size=frame['meta']['size'],
        owned_colony_count=frame['meta']['colonies'],resource_rows_complete=True,raw_scale=SCALE,
        offset=0,total_count=len(rows),has_more=False,returned_count=len(rows),
        page=dict(offset=0,total_entries=len(rows),has_more=False,returned_count=len(rows)),resources=rows))


def decode(reply,binding):
    require(reply.get('status')=='ok' and reply.get('protocol_version')==1 and
            reply.get('result_scope')=='singleplayer','unexpected game response')
    require(all(k in binding and binding[k]==reply.get(k) for k in BINDING)
            and type(binding['country_id']) is int and binding['country_id']>=0
            and type(reply['country_id']) is int and
            all(type(binding[k]) is str and binding[k] for k in ('session_id','player_id')),'binding changed')
    data=reply['data']
    require(data.get('build_id')==BUILD and data.get('country_id',reply['country_id'])==reply['country_id']
            and not any(x.get('mixed_dates') for x in (data,reply)),'wrong build or mixed observation')
    date=reply['game_date']
    day=program.day(date)
    page=data['page']
    rows=data['resources']
    if isinstance(rows,dict):
        fields=rows['fields']
        require(rows.get('table')==1 and isinstance(fields,list) and
                all(type(k) is str for k in fields) and len(set(fields))==len(fields)
                and isinstance(rows.get('rows'),list) and all(isinstance(r,list) for r in rows['rows']),
                'ambiguous record table')
        rows=[dict(zip(fields,r,strict=True)) for r in rows['rows']]
    require(isinstance(rows,list),'resource list required')
    require(data.get('raw_scale')==SCALE,'wrong resource scale')
    require(data.get('resource_rows_complete') is True and 'total_entries' in page and
            'total_count' in data,'incomplete resource page')
    for part in (page,data):
        require(part.get('has_more') is False and part.get('offset')==0 and
                part.get('next_offset') is None and part.get('next_page') is None and
                part.get('total_entries',len(rows))==part.get('total_count',len(rows))==
                part.get('returned_count')==len(rows),'incomplete resource page')
    observed={}
    seen=set()
    for row in rows:
        key=row['resource_key']
        require(key not in seen,'duplicate resource')
        seen.add(key)
        if key not in observer.RESOURCES:
            continue
        vals={k:units(row[v]) for k,v in FIELDS.items()}
        require(str(vals['stock'])==str(row.get('stockpile_raw')),'unconfirmed or inconsistent stock')
        require(vals['revenue']-vals['expenses']==vals['net'],'budget mismatch')
        observed[key]={k:v/SCALE for k,v in vals.items()}
    require(set(observed)==set(observer.RESOURCES),'missing resource')
    meta=dict(size=data['empire_size'],colonies=data['owned_colony_count'])
    require(units(meta['size'])>=0 and type(meta['colonies']) is int and meta['colonies']>=0,'invalid metadata')
    return dict(date=date,days_passed=day,resources=observed,meta=meta,source='pulse',
                prices={key:dict(buy=None,sell=None) for key in observer.MARKET_RESOURCES})


def advise(history):
    """Baseline with the existing causal correction. Never use a deficit as a prohibition."""
    snapshot=history[-1]
    base=reconcile.freeze_prediction(snapshot,run_id='reader44')
    forecast=forecast18.forecast(history,base)
    next_flow={k:round(q,5) for k,q in forecast['expected'].items()}
    watch=[]
    for k in DEFICITS:
        row=snapshot['resources'][k]
        burn=-units(next_flow[k])
        stock=units(row['stock'])
        if burn<=0 or stock<0:
            continue
        duration=int((Decimal(stock)/burn).to_integral_value(rounding=ROUND_CEILING))
        pulse=Pulse(row['stock'],row['revenue'],row['expenses'])
        watch.append(dict(resource=k,months_to_zero=duration,
                          cover_next_tick=max(0,burn-stock)/SCALE,
                          conditional_progress_if_active=float(delta(pulse)) if row['expenses']>0 else None))
    projected={k:max(0,units(snapshot['resources'][k]['stock'])+units(v))/SCALE
               for k,v in next_flow.items()}
    return dict(date=snapshot['date'],next_flow=next_flow,projected_stock=projected,
                watch=sorted(watch,key=lambda w:w['months_to_zero']),
                recommendations_only=True,market_quote=None)


def bridge(server,mode,args):
    require(mode in ('discover','live','replay','receipts'),'unknown transport')
    proc=subprocess.run(['node',str(Path(__file__).with_name('wdrsj44.mjs')),str(server),mode],
                        input=json.dumps(args),text=True,encoding='utf8',capture_output=True,timeout=75)
    if proc.returncode:
        raise ValueError('MCP observation failed: '+next((l[:150] for l in proc.stderr.splitlines()
                          if l.startswith('Error:')),'check build, binding, game and Node'))
    result=json.loads(proc.stdout)
    expected='receiptFacts' if mode=='receipts' else 'ai_player_get_economy'
    require(result['mode']==mode and result['build']==BUILD and result['tool']==expected,
            'MCP provenance changed')
    return result


def receipts(server,events):
    require(isinstance(events,list) and events,'empty order history')
    first=events[0]
    order=OriginalOrder(first['branch'],first['country'],first['operation'])
    require(all(type(first[k]) is str and first[k] for k in ('session','player')),'missing session')
    for event in events:
        require(all(event[k]==first[k] for k in ('session','player','branch','country','operation')),
                'cross-branch or cross-session receipt')
    rows=bridge(server,'receipts',events)['facts']
    for row,facts in zip(events,rows,strict=True):
        order.ingest(row['branch'],row['country'],row['sequence'],row['operation'],facts)
    return order.review()


def replay(server,profile):
    tag=profile.name
    path=profile/'logs/game.log'
    raw=path.read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    pin=None
    if (profile/'study.json').exists():
        from .check42 import load
        case=json.loads((profile/'study.json').read_bytes())['case']
        check=load(profile.parent.parent,tag,case)
        require(check['log']==digest,'log changed')
        pin={k:check['meta'][k] for k in ('seed','manifest','build','case')}
    src=reconcile.validate_snapshots(observer.parse_log(raw.decode('utf8'),tag),tag)
    result=bridge(server,'replay',dict(BINDING,frames=[packet(f,i) for i,f in enumerate(src,1)]))
    require(result['reads'].count('get_economy')==len(src) and
            set(result['reads'])<={'get_session','get_economy'},'unexpected calls')
    history=[]
    predictions=[]
    residuals=[]
    outside=[]
    bounded_misses=[]
    for expected,reply in zip(src,result['frames'],strict=True):
        f=decode(reply,BINDING)
        for k in ('date','resources','meta','days_passed'):
            require(f[k]==expected[k],'changed '+k)
        if history:
            for resource,flow in predictions[-1]['next_flow'].items():
                start=units(history[-1]['resources'][resource]['stock'])
                end=units(f['resources'][resource]['stock'])
                diff=end-start
                if end!=units(predictions[-1]['projected_stock'][resource]):
                    bounded_misses.append(dict(date=f['date'],resource=resource,
                        error=(end-units(predictions[-1]['projected_stock'][resource]))/SCALE))
                actual_rate=units(f['resources'][resource]['net'])
                if diff!=actual_rate:
                    outside.append(dict(date=f['date'],resource=resource,amount=(diff-actual_rate)/SCALE,
                                        consistent_with_floor=(end==0 and start+actual_rate<0),
                                        baseline_matched=diff==units(flow)))
                if diff!=units(flow):
                    residuals.append(dict(date=f['date'],resource=resource,error=(diff-units(flow))/SCALE,
                                          rate_error=(actual_rate-units(flow))/SCALE,
                                          outside_net=(diff-actual_rate)/SCALE))
        history.append(f)
        predictions.append(advise(history))
    return dict(mode='observer_data_through_mcp_replay',log_sha256=digest,pinned=pin,tag=tag,
                frames=len(history),budget_rows=len(history)*len(observer.RESOURCES),
                predictions=predictions,stock_residuals=residuals,stock_checks=(len(history)-1)*len(observer.RESOURCES),
                outside_monthly_net=outside,bounded_misses=bounded_misses,
                exact_stock=not residuals,actual_game_pipe=False)


def live_advice(result,binding):
    reply,=result['frames']
    session,identity,after=(result[k] for k in ('session','identity','after'))
    generation=reply['data']['session_generation']
    require(generation and reply.get('revision') is not None,'missing observation version')
    for r in (session,identity,after):
        require(r.get('status')=='ok' and r.get('result_scope')=='singleplayer' and
                all(r.get(k)==binding[k] for k in BINDING) and r['data'].get('build_id')==BUILD and
                r['data'].get('is_human_controlled') is False and r.get('game_date')==reply['game_date'] and
                r.get('revision')==reply['revision'] and r['data'].get('session_generation')==generation,
                'binding, control or observation changed')
    for r in (session,after):
        info=r['data']
        require(info.get('is_multiplayer') is False and info.get('writer_resumed') is False and
                info.get('operation_count')==0 and info.get('more_operations') is False,'active orders')
    ai=identity['data']
    flags=('research_hold','construction_hold','colonization_hold','colonizer_build_hold',
           'expansion_hold','exploration_hold','special_expansion_hold','native_ai_suppressed',
           'military','ship_construction','army_combat','army_recruitment','army_transport',
           'event_resolution','diplomacy','object_overrides')
    require(ai.get('mode')=='native' and ai.get('bound') is True and ai.get('managed_actions')==[]
            and ai.get('full_strategy',{}).get('active') is False and
            all(ai.get(k) is False for k in flags),'not a passive native AI')
    snapshot=decode(reply,binding)
    return dict(mode='live',native_ai=True,operation_count=0,upstream_writes_allowed=after['data']['writes_allowed'],
                raw_rows=reply['data']['total_count'],observed=snapshot['resources'],meta=snapshot['meta'],
                advice=advise([snapshot]))


def compare_country(observation,save,country_id):
    """Same-date cross-check only. Match by full ID, never by a localized name or list position."""
    require(observation.get('mode')=='live' and observation.get('native_ai') is True and
            observation['advice']['date']==save['date'],'expected a same-day live observation')
    country,=(c for c in save['countries'] if c['country_id']==country_id)
    require(country['player'] is False and not country['budget_residuals'],'unsuitable comparison')
    checks=[]
    for key in observer.RESOURCES:
        for field in FIELDS:
            ledger='income' if field=='revenue' else field
            # Standard text saves omit zero-valued ledger entries.
            checks.append((key+'.'+field,observation['observed'][key][field],country[ledger].get(key,0)))
    checks.extend([('size',observation['meta']['size'],country['empire_size']),
                   ('colonies',observation['meta']['colonies'],country['colonies'])])
    errors=[dict(field=k,live=a,save=b) for k,a,b in checks if units(a)!=units(b)]
    return dict(country_id=country_id,date=save['date'],sha256=save['sha256'],authority=country['authority'],
                origin=country['origin'],checked=len(checks),differences=errors,exact=not errors)


def main():
    cmd=argparse.ArgumentParser()
    cmd.add_argument('server',type=Path)
    cmd.add_argument('--verify-save',type=Path,help='compare live data with a same-day lab save copy')
    cmd.add_argument('--strict-stock',action='store_true',help='return nonzero for any unexplained stock delta')
    group=cmd.add_mutually_exclusive_group(required=True)
    group.add_argument('--discover',action='store_true')
    group.add_argument('--profiles',nargs='+',type=Path)
    group.add_argument('--live-binding',type=Path)
    group.add_argument('--receipts',type=Path)
    args=cmd.parse_args()
    if args.verify_save and not args.live_binding:
        cmd.error('--verify-save requires --live-binding')
    if args.strict_stock and not args.profiles:
        cmd.error('--strict-stock requires --profiles')
    if args.discover:
        obj=bridge(args.server,'discover',{})
    elif args.profiles:
        obj=[replay(args.server,p) for p in args.profiles]
    elif args.receipts:
        obj=receipts(args.server,json.loads(args.receipts.read_bytes()))
    else:
        scope=json.loads(args.live_binding.read_bytes())
        require(set(scope)==set(BINDING),'expected pre-existing observation identifiers only')
        result=bridge(args.server,'live',scope)
        obj=live_advice(result,scope)
        if args.verify_save:
            from .ends18 import snapshot
            obj['verification']=compare_country(obj,snapshot(args.verify_save),scope['country_id'])
    print(json.dumps(obj,indent=2,allow_nan=False))
    if args.verify_save and not obj['verification']['exact']:
        raise SystemExit(1)
    if args.strict_stock and any(not r['exact_stock'] or r['bounded_misses'] or r['outside_monthly_net'] for r in obj):
        raise SystemExit(1)


if __name__=='__main__':
    main()
