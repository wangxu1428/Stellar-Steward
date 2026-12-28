"""Read player-side order evidence from local 4.6.2 text saves.

Only canonical tab-indented records of the laboratory build are supported.
The price sheet covers ordinary metal ships, before other modifiers. Report
paid/committed resources separately from these illustrative script prices.
"""
from collections import Counter
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

from lab.saveinfo import inspect_save


def _require(ok, label):
    if not ok:
        raise ValueError('Unsupported save or script format: '+label)


def _one(pattern, text, label):
    matches=re.findall(pattern,text,re.M)
    _require(len(matches)==1,label)
    return matches[0]


def _block(text, key, depth):
    tab='\t'*depth
    return _one('^'+tab+re.escape(key)+r'=\n'+tab+r'\{\n([\s\S]*?)^'+tab+r'\}$',text,key)


def _records(text, depth):
    tab='\t'*depth
    entries={}
    for m in re.finditer('^'+tab+r'(\d+)=\n'+tab+r'\{\n([\s\S]*?)^'+tab+r'\}$',text,re.M):
        key=int(m[1])
        _require(key not in entries,'duplicate record')
        entries[key]=m[2]
    return entries


def _num(text, key, depth):
    return int(_one('^'+'\t'*depth+key+r'=(\d+)$',text,key))


def _lookup(records, key):
    _require(key in records,'missing reference')
    return records[key]


def _miners(seats, leaders, country):
    total=0
    for seat_id,seat in seats.items():
        if _num(seat,'country',3)!=country or '\t\t\tleader=' not in seat:
            continue
        leader_id=_num(seat,'leader',3)
        if leader_id==4294967295:
            continue
        person=_lookup(leaders,leader_id)
        pos=_block(person,'council_location',2)
        _require(_num(person,'country',2)==country and _num(pos,'id',3)==seat_id
                 and '\t\t\ttype=council_position' in pos,'council seat')
        total+=bool(re.search(r'^\t\ttraits="trait_ruler_space_miner"$',person,re.M))
    return total


def _fleet_counts(fleets, owned):
    counts=Counter()
    for number in owned:
        fleet=_lookup(fleets,number)
        kind=_one(r'^\t\tship_class=shipclass_(\w+)$',fleet,'ship class')
        counts[kind]+=len(_block(fleet,'ships',2).split())
    return dict(counts)


def _resources(order, level):
    resources=_block(order,'resources',level)
    result={}
    for line in resources.splitlines():
        m=re.fullmatch(r'\s*([a-z_]+)=(\d+(?:\.\d+)?)',line)
        _require(m and m[1] not in result,'order resources')
        result[m[1]]=float(m[2])
    return result


def _queued(item, country, deposits, designs):
    if _num(item,'paying_country',4)!=country:
        return None
    kind=_one(r'^\t\t\t\tbuildable_(\w+)=$',item,'queue kind')
    if kind=='clear_deposit_blocker':
        block=_block(item,'buildable_clear_deposit_blocker',4)
        target=_lookup(deposits,_num(block,'deposit',5))
        kind=_one(r'^\t\ttype="(\w+)"$',target,'deposit')
    elif kind=='ship':
        block=_block(_block(item,'buildable_ship',4),'ship_design_implementation',5)
        target=_lookup(designs,_num(block,'design',6))
        kind=_one(r'^\t+ship_size="(\w+)"$',target,'ship design')
    return dict(kind=kind,resources=_resources(item,4))


def _read_state(text):
    country=_num(_block(text,'player',0),'country',2)
    empire=_lookup(_records(_block(text,'country',0),1),country)
    leaders=_records(_block(text,'leaders',0),1)
    seats=_records(_block(_block(text,'council_positions',0),'council_positions',1),2)
    miners=_miners(seats,leaders,country)
    capital=_num(empire,'capital',2)
    colony=_lookup(_records(_block(text,'colony',0),1),capital)
    planet_id=_num(_block(colony,'carrier',2),'reference',3)
    planets=_records(_block(_block(text,'planets',0),'planet',1),2)
    planet=_lookup(planets,planet_id)
    _require(_num(planet,'owner',3)==country and _num(planet,'colony',3)==capital,'capital')
    deposits=_records(_block(text,'deposit',0),1)
    types=[_one(r'^\t\ttype="(\w+)"$',_lookup(deposits,int(k)),'deposit')
           for k in _block(planet,'deposits',3).split()]
    owned=[int(k) for k in re.findall(r'^\t+fleet=(\d+)$',
           _block(_block(empire,'fleets_manager',2),'owned_fleets',3),re.M)]
    _require(owned and len(set(owned))==len(owned),'player fleets')
    fleets=_records(_block(text,'fleet',0),1)
    ships=_records(_block(text,'ships',0),1)
    orders=[]
    completions=[]
    mines=[]
    for number in owned:
        fleet=_lookup(fleets,number)
        kind=_one(r'^\t\tship_class=shipclass_(\w+)$',fleet,'ship class')
        if kind in ('science_ship','constructor','mining_station','research_station'):
            for k in _block(fleet,'ships',2).split():
                ship=_lookup(ships,int(k))
                _require(_num(ship,'fleet',2)==number,'membership')
                date=_one(r'^\t\tconstruction_date=\s*"(\d+\.\d+\.\d+)"$',ship,'ship date')
                completions.append(dict(kind=kind,date=date))
                if kind=='mining_station' and '\n\t\t\torbit=\n' in fleet:
                    orbit=_block(_block(fleet,'orbit',3),'orbitable',4)
                    if '\t\t\t\t\tplanet=' in orbit:
                        target=_num(orbit,'planet',5)
                        body=_lookup(planets,target)
                        _require(_num(body,'shipclass_orbital_station',3)==number,'orbital station')
                        for key in _block(body,'deposits',3).split():
                            deposit=_lookup(deposits,int(key))
                            _require(_num(_block(deposit,'deposit_holder',2),'id',3)==target,'deposit holder')
                            output=_one(r'^\t\ttype="(\w+)"$',deposit,'station deposit')
                            mines.append(dict(date=date,deposit=output))
        if '\t\t\tbuild_orbital_station_order=\n' in fleet:
            order=_block(_block(fleet,'current_order',2),'build_orbital_station_order',3)
            orders.append(dict(kind=_one(r'^\t\t\t\tclass=shipclass_(\w+)$',order,'station'),
                               resources=_resources(order,4)))
    items=_block(_block(_block(text,'construction',0),'item_mgr',1),'items',2)
    designs=_records(_block(text,'ship_design',0),1)
    for item in _records(items,3).values():
        pending=_queued(item,country,deposits,designs)
        if pending is not None:
            orders.append(pending)
    return dict(space_miner_councillors=miners,capital_deposits=sorted(types),mines=mines,
                ships=_fleet_counts(fleets,owned),current_orders=orders,
                ship_dates=sorted(completions,key=lambda r:r['date']))


def _mineral_cost(price, category, count, multiplier):
    cost=price*(1+count*multiplier if category=='station_gatherers' else 1)
    _require(cost>0,'nonpositive cost')
    return round(cost,6)


def prices(game_root, miners):
    """Restricted baseline script costs. Do not infer a transaction from a price."""
    def script(name):
        body=(Path(game_root)/'common'/name).read_text('utf-8-sig')
        return re.sub(r'#[^\n]*','',body)

    def definition(body, key):
        return _one('^'+key+r'\s*=\s*\{([\s\S]*?)^\}',body,key)

    variables=script('scripted_variables/03_scripted_variables_ships.txt')
    sizes=script('ship_sizes/00_ship_sizes.txt')
    traits=definition(script('traits/00_scientist_traits.txt'),'trait_ruler_space_miner')
    mult=float(_one(r'station_gatherers_cost_mult\s*=\s*(-?[\d.]+)',traits,'station modifier'))
    blockers=script('deposits/01_blocker_deposits.txt')
    result={}
    for key in ('constructor','science','mining_station','research_station'):
        body=definition(sizes,key)
        resource='minerals' if key.endswith('_station') else 'alloys'
        cat=_one(r'^\s*category\s*=\s*(\w+)',body,key)
        var=_one(r'country_uses_bio_ships\s*=\s*no\s*\}\s*\}\s*'+resource+r'\s*=\s*(@\w+)',body,key)
        base=float(_one('^'+var+r'\s*=\s*(\d+(?:\.\d+)?)',variables,var))
        result[key]=dict(resource=resource,base=base,
                         with_space_miner_only=_mineral_cost(base,cat,miners,mult))
    result['constructor']['days']=int(_one(r'^@construction_build_time\s*=\s*(\d+)\b',variables,'construction days'))
    for key in ('d_decrepit_dwellings','d_failing_infrastructure','d_forgotten_civilization'):
        body=definition(blockers,key)
        result[key]=dict(resource='energy',base=int(_one(r'energy\s*=\s*(\d+)',body,key)),
                         days=int(_one(r'^\s*time\s*=\s*(\d+)',body,key)))
    return result


def inspect_orders(save_path, game_root):
    info=inspect_save(save_path,expected_version='4.6.2')
    _require(info['player_count']==1 and not info['ironman'] and not info['multiplayer'],'single player')
    blob=Path(save_path).read_bytes()
    _require(hashlib.sha256(blob).hexdigest()==info['sha256'],'save changed')
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        state=_read_state(archive.read('gamestate').decode('utf-8').replace('\r\n','\n'))
    return dict(date=info['date'],version=info['version'],**state,
                reference_prices=prices(game_root,state['space_miner_councillors']))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('save',type=Path)
    ap.add_argument('game',type=Path)
    args=ap.parse_args()
    print(json.dumps(inspect_orders(args.save,args.game),indent=2))
