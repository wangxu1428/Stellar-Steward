"""Reconcile the 2210.01.01 pulse to the 2210.01.02 save in suitega18.

Read-only, retrospective 4.6.2 evidence. A matched cost is not an observed
payment. In particular, the save lacks queue creation times and event choices.
"""
import argparse
from collections import Counter
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import zipfile

from . import ends18, paired18, panel17
from .order_save16 import _block, _num, _one, _queued, _records, _require

ROOT=Path(__file__).resolve().parents[1]
ARMS={'native':'ga18n','rule18':'ga18r','gpu18':'ga18g'}
DAY='2210.01.01'
SAVE='2210.01.02'


def rules(game):
    """Pin local vanilla rule sources, including the two applicable categories."""
    sources={}
    def read(key):
        blob=(game/(key+'.txt')).read_bytes()
        sources[key]=sha256(blob).hexdigest()
        return re.sub(r'#.*','',blob.decode('utf-8-sig').replace('\r',''))
    def value(body,key):
        return float(_one(r'^\s*'+key+r'\s*=\s*(-?[\d.]+)\s*$',body,key))
    def section(body,key):
        return _one(r'^'+key+r' = \{\n([\s\S]*?)^\}',body,key)
    defs=read('common/defines/00_defines')
    base=read('common/scripted_variables/00_scripted_variables')
    ga=section(read('common/static_modifiers/00_static_modifiers'),'difficulty_grand_admiral')
    trait=section(read('common/traits/04_species_traits'),'trait_nomadic')
    for key,category in [('01_gestalt_drones','maintenance_drone'),('02_other_categories','civilian')]:
        category_body=section(read('common/pop_categories/'+key),category)
        _require('inline_script = "pop_categories/resettlement_costs"' in category_body,'cost category')
    costs=read('common/inline_scripts/pop_categories/resettlement_costs')
    _require('energy = @resettlement_energy' in costs and 'unity = @resettlement_unity' in costs,'costs')
    event=read('events/envoy_events')
    option=event.split('id = envoy_events.225\n',1)[1].split('name = envoy_events.225.B',1)[0]
    _require(all(k in option for k in ('flag = recent_envoy_event','days = 5400','name = envoy_events.225.A',
                                      'kill_leader =','fire = yes','value >= 30','influence = -30'))
             and 'NOT = { is_fanatic_egalitarian = yes }' in
             event.split('id = envoy_events.5\n',1)[1].split('name = envoy_events.5.A',1)[0],'envoy options')
    actions=read('common/on_actions/00_on_actions')
    _require('envoy_events.225' in section(actions,'on_five_year_random_pulse_country_negative_list')
             and 'envoy_events.230' in section(actions,'on_leader_assigned'),'envoy triggers')
    return dict(bulk=value(defs,'POP_BULK_UNIT_SIZE'),floor=round(1+value(defs,'MIN_ECONOMIC_MODIFIER_MULT'),5),
                ga=value(ga,'pop_resettlement_cost_mult'),nomadic=value(trait,'pop_resettlement_cost_mult'),
                energy=value(base,'@resettlement_energy'),unity=value(base,'@resettlement_unity'),
                exempt=re.findall(r'has_valid_civic\s*=\s*(\w+)',costs),sources=sources)


def transfer(country,colonies,groups):
    """Require one balanced transfer across two of this country's colonies."""
    movements={}
    species=set()
    for key in ends18._indices(country,'owned_planets'):
        colony=colonies[key]
        # last_month_growth_data also nests a field named current_month_growth_details.
        current=_block(colony,'current_month_growth_data',2)
        if 'GROWTH_CAT_RESETTLE' not in current:
            continue
        detail=_block(current,'current_month_growth_details',3)
        amount=int(_one(r'key="GROWTH_CAT_RESETTLE"\s+value=(-?\d+)$',detail,'resettled'))
        start=_num(_block(current,'growth_and_size',3),'month_start_size',4)
        refs=re.findall(r'^\t{4}key=(\d+)$',_block(current,'species',3),re.M)
        if len(refs)!=1 or _num(colony,'num_pops',2)-start!=amount:
            return None
        species.add(int(refs[0]))
        movements[key]=amount
    if len(movements)!=2 or len(species)!=1 or sum(movements.values()) or not max(movements.values()):
        return None
    target=max(movements,key=movements.get)
    origin=min(movements,key=movements.get)
    sid=species.pop()
    # Small emigrant groups may disappear. Require a matching destination group.
    matches=[]
    for group in groups.values():
        if 'current_month_growth_details=' not in group or _num(group,'planet',2)!=target:
            continue
        detail=_block(group,'current_month_growth_details',2)
        key=_block(group,'key',2)
        if _num(key,'species',3)==sid and re.findall(r'key="GROWTH_CAT_RESETTLE"\s+value=(-?\d+)',detail)==[str(movements[target])]:
            matches.append(_one(r'^\t{3}category="(\w+)"$',key,'category'))
    if len(matches)!=1:
        return None
    return dict(source_colony=origin,target_colony=target,species=sid,category=matches[0],
                outgoing=movements[origin],incoming=movements[target])


def resettlement(move,traits,civics,player,prices):
    """Price only the two observed populations under their actual difficulty."""
    if not move or not 0<move['incoming']<=prices['bulk']:
        return None
    if player and move['category']=='civilian' and 'trait_nomadic' in traits:
        modifier=prices['nomadic']
    elif not player and move['category']=='maintenance_drone' and 'trait_hive_mind' in traits:
        modifier=prices['ga']
    else:
        return None
    mult=max(prices['floor'],1+modifier)
    amounts={key:round(-prices[key]*move['incoming']/prices['bulk']*mult,5) for key in ('energy','unity')}
    if set(civics).intersection(prices['exempt']):
        del amounts['unity']
    return dict(kind='resettlement',expected=amounts,strength='paired_transfer_and_script_cost',
                evidence=dict(**move,player=player,modifier=modifier,multiplier=mult))


def ship_order(cid,index):
    """Select by payer and physical queue links before inspecting the bill."""
    ships=[(k,s) for k,s in index['items'].items()
           if 'buildable_ship=' in s and _num(s,'paying_country',4)==cid]
    if len(ships)!=1:
        return None
    item,body=ships[0]
    queue=_num(body,'queue',4)
    q=index['queues'][queue]
    ship=_block(body,'buildable_ship',4)
    base=_num(_block(ship,'orbitable',5),'starbase',6)
    station=index['starbases'][base]
    if (_num(q,'owner',4)!=cid or '\t\t\t\ttype=ships\n' not in q
            or _block(q,'items',4).split()!=[str(item)]
            or _num(station,'shipyard_build_queue',3)!=queue
            or _num(station,'station',3)!=_num(_block(q,'location',4),'id',5)):
        return None
    progress=float(_one(r'^\t{4}progress=([\d.]+)$',body,'progress'))
    # Narrow audit of the observed early corvette queue states, not a date decoder.
    if progress not in (1,1.1) or _num(body,'progress_needed',4)!=60:
        return None
    order=_queued(body,cid,{},index['designs'])
    if order['kind']!='corvette':
        return None
    return dict(kind='corvette_order',expected={k:-v for k,v in order['resources'].items()},
                strength='linked_queue_creation_time_unobserved',
                evidence=dict(queue=queue,item=item,starbase=base,payer_matches_owner=True,
                              progress=progress,progress_needed=60,paid_at_observed=False))


def envoy(cid,country,leaders,systems,stock):
    """The flag applies to several events. Never promote it to an observed option."""
    flags=_block(country,'flags',2)
    if 'recent_envoy_event=' not in flags or 'election_under_way=' not in flags:
        return None
    flag=_block(flags,'recent_envoy_event',3)
    date=_num(flag,'flag_date',4)
    if (date!=_num(flags,'election_under_way',3) or _num(flag,'flag_days',4)!=5399
            or _one(r'^\t\tnext_election=\s*"([\d.]+)"$',country,'election')!=DAY
            or '"ethic_fanatic_egalitarian"' not in _block(country,'ethos',2) or stock<30):
        return None
    fresh=[k for k,v in leaders.items() if '\t\tclass="envoy"\n' in v
           and re.search(r'^\t\tcountry='+str(cid)+r'$',v,re.M)
           and re.search(r'^\t\trecruitment_date=\s*"'+re.escape(SAVE)+r'"$',v,re.M)]
    claims=[s for s,v in systems.items() if '\t\tclaims=\n' in v and
            re.search(r'\bowner='+str(cid)+r'\s+date=\s*"'+re.escape(DAY)+r'"\s+claims=',_block(v,'claims',2))]
    if len(fresh)!=1 or claims:
        return None
    return dict(kind='envoy_events.225.A',expected={'influence':-30},strength='circumstantial_only',
                evidence=dict(recent_envoy_event=date,flag_days=5399,same_day_election=True,
                              new_envoy=fresh[0],recruitment_date=SAVE,new_claims=claims,
                              excludes_5A='fanatic_egalitarian',choice_observed=False,
                              alternative='230.A also fires an envoy but does not itself set the flag'))


def attribute(changes,candidate):
    """Treat coupled costs as one hypothesis. Never partly match, or fit a sum."""
    if candidate and changes==candidate['expected']:
        return candidate
    return dict(kind='unresolved',strength='insufficient',evidence={'rejected':candidate},expected={})


def audit_arm(path,controller,summary,prices):
    plan=json.loads((path/'plan.json').read_text('utf8'))
    result=json.loads((path/'result.json').read_text('utf8'))
    raw=(path/'logs/game.log').read_bytes()
    _require(result['kind']=='game' and result['build']=='4.6.2' and not result['script_alerts']
             and plan['params']['controller']==result['controller']==controller
             and path.name==plan['run_id']==result['run_id']
             and sha256(raw).hexdigest()==result['log_hash'],'ledger')
    ledgers=panel17.read(raw.decode('utf8',errors='replace'),plan)
    rows={who['country_id']:(who,frames) for who,frames in ledgers.values()}
    _require(len(rows)==len(ledgers)==summary['empires'],'panel')
    blob=(path/'save games/lab'/('autosave_'+SAVE+'.sav')).read_bytes()
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        text=archive.read('gamestate').decode('utf8').replace('\r\n','\n')
    _require(_one(r'^date="([\d.]+)"$',text,'date')==SAVE and 'v4.6.2"' in text[:80],'terminal date')
    galaxy=_block(text,'galaxy',0)
    _require(all('\t'+v+'\n' in galaxy for v in ('difficulty=grand_admiral','scaling=scaling_off',
             'difficulty_adjusted_ai_modifiers=no')),'GA rules')
    player=_num(_block(text,'player',0),'country',2)
    index={k:_records(_block(text,k,0),1) for k in
           ('country','colony','species_db','pop_groups','galactic_object','leaders','ship_design')}
    mgr=_block(text,'construction',0)
    ship_index=dict(items=_records(_block(_block(mgr,'item_mgr',1),'items',2),3),
                    queues=_records(_block(_block(mgr,'queue_mgr',1),'queues',2),3),
                    starbases=_records(_block(_block(text,'starbase_mgr',0),'starbases',1),2),
                    designs=index['ship_design'])
    out=[]
    for i,cid in enumerate(sorted(rows),1):
        unit=f'C{i:02d}'
        who,frames=rows[cid]
        close=frames[-1]
        country=index['country'][cid]
        _require(len(frames)==121 and close['date']==DAY and who['player']==(cid==player),'panel date')
        final=dict(colonies=len(ends18._indices(country,'owned_planets')),**ends18._economy(country))
        changes=paired18._match(close,final,separate_close=True)
        source=[r for r in summary['rows'] if r['controller']==controller and r['unit']==unit]
        _require(len(source)==1 and source[0]['origin']==who['origin']
                 and source[0]['post_pulse_changes']==changes
                 and source[0]['stock_matches_next_day']==(not changes),'summary mismatch')
        if not changes:
            continue
        candidate=None
        if changes.keys()<= {'energy','unity'}:
            move=transfer(country,index['colony'],index['pop_groups'])
            if move:
                traits=_block(index['species_db'][move['species']],'traits',2)
                civics=_block(_block(country,'government',2),'civics',3)
                candidate=resettlement(move,re.findall(r'trait="(\w+)"',traits),re.findall(r'"(\w+)"',civics),
                                       cid==player,prices)
        elif changes.keys()=={'alloys'}:
            candidate=ship_order(cid,ship_index)
        elif changes.keys()=={'influence'}:
            candidate=envoy(cid,country,index['leaders'],index['galactic_object'],close['resources']['influence']['stock'])
        verdict=attribute(changes,candidate)
        for key,delta in changes.items():
            out.append(dict(controller=controller,unit=unit,group=path.name+'-'+unit,country_id=cid,
                            resource=key,pulse=close['resources'][key]['stock'],save=final['stock'].get(key,0),
                            delta=delta,**verdict))
    return dict(log_sha256=result['log_hash'],save_sha256=sha256(blob).hexdigest(),
                seed=result['baseline'],rows=out)


def report(game,profiles,summary_path):
    source=summary_path.read_bytes()
    summary=json.loads(source)
    _require(summary['version']=='4.6.2' and summary['terminal_save']==SAVE and summary['last_settlement']==DAY
             and len(summary['rows'])==len(ARMS)*summary['empires'],'suite')
    prices=rules(game)
    arms={k:audit_arm(profiles/v,k,summary,prices) for k,v in ARMS.items()}
    _require(len({a['seed'] for a in arms.values()})==1,'baseline')
    rows=[row for a in arms.values() for row in a.pop('rows')]
    return dict(pulse=DAY,save=SAVE,rows=rows,counts=dict(Counter(x['kind'] for x in rows)),
                groups=len({x['group'] for x in rows}),direct_payment_events_observed=0,
                summary_sha256=sha256(source).hexdigest(),arms=arms,rules=prices,
                limitations=['Retrospective evidence only. No observed billing timestamp.',
                             'Energy and unity in a group refer to one transfer.',
                             'Queue progress does not date an order. An envoy flag does not identify an event.'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game',type=Path,default=os.environ.get('STELLARIS_DIR','D:/steam/steamapps/common/Stellaris'))
    args=parser.parse_args()
    checks=ROOT/'work/checks/joint14'
    doc=report(args.game,ROOT/'work/tmp/lab14/profiles',checks/'suitega18/summary.json')
    target=checks/'gaps19/report.json'
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(doc,indent=2,allow_nan=False)+'\n','utf8')
    print(doc['counts'],doc['groups'])
