"""Read local section, hull and component data. Supports the reviewed standard-ship subset only."""
from versioncheck import game,clean
from fleet_inputs import weapon_rows
import re
c=game/'common'
weapons={r['key']:r for r in weapon_rows}
def fields(s,name):return re.findall(r'\b'+name+r'\s*=\s*"?([\w@.\-]+)',s)
def field(s,name,default=''):
    v=fields(s,name)
    return v[0] if v else default
def braces(s,name):
    a=re.search(r'\b'+name+r'\s*=\s*\{',s)
    if not a:return ''
    d=1
    for i in range(a.end(),len(s)):
        d+=(s[i]=='{')-(s[i]=='}')
        if d==0:return s[a.end():i]
    raise ValueError(name)
def constants(s):return dict(re.findall(r'(?m)^\s*(@\w+)\s*=\s*([@\w.\-]+)',s))
var={}
for f in sorted((c/'scripted_variables').glob('*.txt')):var.update(constants(clean(f)))
def readblocks(folder,kind):
    out={}
    for f in sorted((c/folder).glob('*.txt')):
        text=clean(f)
        if folder=='section_templates' and f.stem not in ['corvette','cruiser','other','battleship','titan','biogenesis_mauler']:continue
        local=var|constants(text)
        for m in re.finditer(r'(?m)^('+kind+r')\s*=\s*\{',text):
            body=braces(text[m.start():],m[1])
            key=field(body,'key')
            if key:out[key]=body,local
    return out
parts=readblocks('component_templates',r'\w+_component_template')
sections=readblocks('section_templates','ship_section_template')
hulls=clean(c/'ship_sizes/00_ship_sizes.txt')+'\n'+clean(c/'ship_sizes/00_biogenesis.txt')
shiptr=clean(c/'scripted_triggers/07_scripted_triggers_ships.txt')
def techs(s):return set(re.findall(r'\btech_\w+',braces(s,'prerequisites')))
def stats(key):
    body,nums=sections[key] if key in sections else parts[key]
    def num(x):
        for _ in range(6):
            if not x.startswith('@'):return float(x)
            x=nums[x]
        raise ValueError(key)
    if key=='SMALL_BIO_ARMOR_1':
        body+=clean(c/'inline_scripts/ship_components/bio_ship_armor.txt').replace('$SIZE$','s').replace('$TIER$','1')
    cost=braces(braces(body,'resources'),'cost')
    assert not re.search(r'\b(?:volatile_motes|exotic_gases|minor_artifacts|nanites)\s*=',cost),(key,cost)
    assert 'country_uses_bio_ships = yes' not in cost,(key,cost)
    price={k:num(field(cost,k,'0'))*num(field(cost,'mult','1')) for k in ('alloys','food','rare_crystals') if field(cost,k)}
    assert price or not cost,(key,cost)
    power=num(field(body,'power',weapons.get(key,{}).get('power','0')))
    return price,power,techs(body)
def assess(hull,load,core):
    body=braces(hulls,hull)
    assert body and set(re.findall(r'"(\w+)"\s*=',braces(body,'section_slots')))==set(load)
    assert sorted(fields(body,'required_component_set'))==sorted(field(parts[p][0],'component_set') for p in core)
    keys=list(core)
    for position,(key,slots) in load.items():
        item=sections[key][0]
        assert hull in fields(item,'ship_size') and position in fields(item,'fits_on_slot'),(hull,position,key)
        keys.append(key)
        choices={field(z,'name'):field(z,'template') for z in re.findall(r'component_slot\s*=\s*\{([^{}]+)\}',item)}
        for size in ['small','medium','large','aux']:
            for i in range(int(field(item,size+'_utility_slots',0))):choices[size.upper()+'_UTILITY_'+str(i+1)]=size
        for slot,part in slots.items():
            typ=choices[slot]
            actual=field(parts[part][0],'size').lower()
            assert actual=={'small_turret':'small','large_turret':'large','medium_missile_turret':'torpedo','point_defence_turret':'point_defence','large_strike_craft':'large','invisible_extra_large_fixed':'extra_large','invisible_missile_turret':'torpedo','invisible_point_defence_turret':'point_defence'}.get(typ,typ),(slot,part,typ,actual)
            if actual=='large':assert ('HANGAR' in part)==(typ=='large_strike_craft')
            keys.append(part)
    price={};power=0
    req=techs(body)
    anyof=[]
    for part in keys:
        a,p,t=stats(part)
        for resource,x in a.items():
            if x:price[resource]=price.get(resource,0)+x
        power+=p
        s=(parts if part in parts else sections)[part][0]
        if 'OR' in braces(s,'prerequisites'):anyof.append(t)
        else:req.update(t)
        for rule in re.findall(r'(ship_uses_\w+)\s*=\s*yes',s):
            sizes=fields(braces(shiptr,rule),'is_ship_size')
            if sizes:assert hull in sizes,(part,rule,hull)
    assert all(t & req for t in anyof),anyof
    return price,power,sorted(req)
if __name__=='__main__':
    for key in ['CORVETTE_MID_S3','LIGHT_MILITARY_STATION_SECTION','MISSILE_1','MISSILE_5','TORPEDO_1','CORVETTE_CLOAKING_1','AUTO_REPAIR','COMBAT_COMPUTER_TORPEDO_BASIC','COMBAT_COMPUTER_SWARM_BASIC','PLATFORM_FISSION_REACTOR','CORVETTE_FISSION_REACTOR','CRUISER_FUSION_REACTOR','FLAK_BATTERY_1','SMALL_RED_LASER','STRIKE_CRAFT_HANGAR_1','LARGE_SCOUT_HANGAR_1','LARGE_MASS_DRIVER_1','MEDIUM_ARMOR_1','MEDIUM_SHIELD_1','MEDIUM_CRYSTAL_ARMOR_1','SHIP_THRUSTER_3','SENSOR_3','HYPER_DRIVE_1','COMBAT_COMPUTER_CARRIER_ADVANCED','FIRE_CONTROL_1','AFTERBURNER_1']:
        try:print(key,field(parts.get(key,('',))[0],'size'),stats(key))
        except Exception as e:print('check',key,repr(e))
    for k,v in sections.items():
        if k.startswith(('BATTLESHIP','CRUISER','TITAN')):
            print(k,fields(v[0],'name'),re.findall(r'(\w+_utility_slots)\s*=\s*(\d+)',v[0]))
