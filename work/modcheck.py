from modbuild import root,game,spec,trees,res,modfile,plans,preview,ship_pages
from pathlib import Path
import re,os,math,json
from collections import Counter
def read(f):return f.read_text('utf-8-sig')
def parse(src):
    parts=re.findall(r'"[^"]*"|[{}]|[><!]?=|[<>]|[^\s{}"=<>!]+',re.sub(r'#.*','',src))
    def group(i):
        g=[]
        while i<len(parts) and parts[i]!='}':
            key=parts[i]
            if key=='{':
                child,i=group(i+1)
                assert parts[i]=='}'
                g.append(('__stage__','=',child))
                i+=1
                continue
            assert key not in ('=','{','<','>'),(key,i)
            i+=1
            if i==len(parts) or parts[i] not in ['=','<','>','<=','>=','!=']:g.append((key,'',None));continue
            op=parts[i];v=parts[i+1]
            assert v not in ('}','=')
            i+=2
            if v=='{':
                v,i=group(i)
                assert parts[i]=='}'
                i+=1
            else:v=v.strip('"')
            g.append((key,op,v))
        return g,i
    t,i=group(0)
    assert i==len(parts)
    return t
def get(obj,k,default=None):
    return next((v for a,op,v in obj if a==k),default)
def allv(obj,k):return [v for a,op,v in obj if a==k]
def keys(obj):return [a for a,op,v in obj]
def flatten(g):
    for k,op,v in g:
        yield k,op,v
        if isinstance(v,list):yield from flatten(v)
mods={f.relative_to(root).as_posix():parse(read(f)) for f in root.rglob('*.txt')}
flats=list(flatten(sum(mods.values(),[])))
def group(k):
    return {key:v for f,o in mods.items() if f.startswith('common/'+k+'/') for key,op,v in o}
sv=group('script_values');st=group('scripted_triggers');auto=group('colony_automation');exc=group('colony_automation_exceptions')
ev={int(get(v,'id').split('.')[-1]):v for k,op,v in mods['events/sst_steward_events.txt'] if k in ('carrier_event','country_event')}
hidden={int(get(v,'id').split('.')[-1]):v for k,op,v in mods['events/sst_war_book.txt'] if k=='country_event'}
assert set(hidden)=={401,402}
assert set(ev)==set(range(1,15))|{16}|set(range(107,115))|set(range(201,209))|set(range(210,228))|set(range(230,246))|set(range(301,313))|set(range(501,508))|set(range(510,517))|set(range(601,612))|set(range(621,625))|set(range(631,634))|set(range(641,644))|set(range(701,705))|set(range(711,714))|set(range(721,724))|set(range(731,735))|set(range(801,804))|set(range(811,815))|set(range(821,825))|{901,902}|set(range(911,914))|set(range(921,925))|set(range(931,934))|set(range(941,944))|set(range(951,958))|set(range(961,964))|set(range(1001,1008))|set(range(1101,1107))|set(range(1201,1204))|{1301,1302}|set(range(1401,1411))|set(range(1501,1506))|set(range(1601,1606)),ev.keys()
assert len(auto)==71+6 and len(exc)==7,(len(auto),len(exc))
assert set(get(v,'category') for v in auto.values())=={'planet_automation_designation_construction'}
assert not [k for k,op,v in flats if k.startswith(('set_ai_','clear_ai_')) or k in ['add_resource','add_building','add_district','destroy_building','remove_building','add_monthly_resource_mult','add_modifier','set_market_leader','add_pop','kill_pop','change_government','set_policy','remove_ship_design','refresh_auto_generated_ship_designs','create_ship','create_fleet','remove_country_flag']]
designs=allv(mods['common/global_ship_designs/sst_designs.txt'],'ship_design')
assert len(designs)==len(plans)==16
assert {get(d,'name') for d in designs}=={p.name for p in plans.values()}
for k,p in plans.items():
    d=next(d for d in designs if get(d,'name')==p.name)
    stages=allv(get(d,'growth_stages',[]),'__stage__') if p.bio else [d]
    assert len(stages)==len(p.stages)
    for stg,(hull,load,core) in zip(stages,p.stages):
        assert get(stg,'ship_size')==hull and allv(stg,'required_component')==core
        assert len(allv(stg,'section'))==len(load)
        for pos,(section,equipment) in load.items():
            sec=next(x for x in allv(stg,'section') if get(x,'slot')==pos)
            assert get(sec,'template')==section
            slots=[(get(x,'slot'),get(x,'template')) for x in allv(sec,'component')]
            assert len(slots)==len(equipment) and dict(slots)==equipment
    own=ev[preview[k]]
    btn=next(x for x in allv(own,'option') if get(x,'name')=='sst_add_'+k)
    action=get(get(btn,'hidden_effect'),'if')
    assert keys(action)==['limit','create_ship_design','add_ship_design','set_country_flag']
    assert get(action,'limit')==get(btn,'trigger') and get(action,'set_country_flag')==p.flag
    assert get(get(action,'create_ship_design'),'design')==p.name and get(action,'add_ship_design')=='last_created_design'
    assert get(get(btn,'trigger'),'is_ai')=='no' and set(allv(get(btn,'trigger'),'has_technology'))==set(p.req)
for effect in ('create_ship_design','add_ship_design','set_country_flag'):
    assert len(allv(flats,effect))==len(plans)
for fname,data in mods.items():
    for k,op,v in flatten(data):
        if k in ('set_country_flag','remove_country_flag'):
            assert fname=='events/sst_steward_events.txt' and v in {p.flag for p in plans.values()}
for k,op,v in flats:
    if k.startswith('sst_') and v in ('yes','no'):assert k in st or k in group('scripted_effects'),k
    if k in ('carrier_event','country_event'):
        target=int(get(v,'id').split('.')[-1])
        assert (target in ev or target in hidden) and (target>100)==(k=='country_event'),(target,k)
    if isinstance(v,str) and 'value:sst_' in v:assert v.split(':')[-1] in sv,v
    if isinstance(v,str) and 'value:potential_revolt_situation_monthly_progress_estimation' in v:
        assert re.search(r'^potential_revolt_situation_monthly_progress_estimation\s*=\s*\{',
                         read(game/'common/script_values/00_script_values.txt'),re.M)
    if k=='should_ai_use_job_micro':assert v=='yes'
def expand_joint(items,seen=()):
    for k,op,a in items:
        if k.startswith('sst_joint_calc_'):
            assert a=='yes' and k not in seen
            yield from expand_joint(group('scripted_effects')[k],seen+(k,))
        else:yield (k,op,a)
for f in root.rglob('*.yml'):
    assert f.read_bytes().startswith(b'\xef\xbb\xbf')
    strings=dict(re.findall(r'^ (\S+):0 "(.*)"$',read(f),re.M))
    assert all(p.name in strings for p in plans.values())
    assert all(k in strings for k in ('edict_sst_fleet_report','edict_sst_fleet_report_desc','sst_fleet_read'))
    for page,e in ev.items():
        assert get(e,'title') in strings
        for opt in allv(e,'option'):assert get(opt,'name') in strings
        effect=list(expand_joint(get(e,'immediate')))
        defined={get(a,'which') for k,op,a in flatten(effect) if k=='set_variable'}|{get(a,'variable') for k,op,a in flatten(effect) if k=='export_trigger_value_to_variable'}
        for desc in allv(e,'desc'):
            s=strings[desc if isinstance(desc,str) else get(desc,'text')]
            assert s.count('§!')*2==s.count('§'),s
            assert not set(re.findall(r'\[Root\.(sst_\w+)\]',s))-defined
    assert len(strings)>60 and all(a in strings for a in ['edict_sst_empire_report','edict_sst_empire_report_desc','sst_read_tt'])
for typ,req in [('buildings',{v for k,op,v in flats if k=='building'}),('districts',{x for k,op,v in flats if k=='prio_districts' for x in keys(v)}),('zones',{x for k,op,v in flats if k=='prio_zones' for x in keys(v)}),('traditions',{v for k,op,v in flats if k=='has_tradition'}),('pop_jobs',{v for k,op,v in flats if k=='job'})]:
    defs=set()
    for f in (game/'common'/typ).rglob('*.txt'):
        defs.update(re.findall(r'(?m)^\s*(\w+)\s*=\s*\{',re.sub(r'#.*','',read(f))))
    print(typ,len(req),'missing',sorted(req-defs))
    assert not req-defs
print('Native reference gate passed')
