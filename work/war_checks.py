"""Native script interpreter against a literal month-by-month reference and installed rule definitions."""
from modsim import Run,hidden,ev,group,get,keys,allv,auto,game,read,mods,flatten
from modbuild import tracked,fleetprices,mauler,weaver
from war_cost import baseline
from shipdb import var,braces,field,clean,c
from collections import Counter
from math import isclose,ceil
from random import Random
import re
def groupassert():
    ant,spider=baseline()
    assert (ant,spider)==({'alloys':86,'food':250},{'alloys':109,'food':545.5})
    for layout,rate in [(ant,mauler),(spider,weaver)]:
        assert (layout['alloys'],layout['food'])==(rate['a'],rate['f'])
    for k,rate in fleetprices.items():
        t=re.sub(r'_stage_\d','_stage_1',k)
        assert int(var['@'+t+'_build_time'])==rate['d']
    src=clean(c/'megastructures/11_mega_shipyard.txt')
    for stage,count,speed,power in [('0',0,0,5),('1',5,.33,10),('2',10,.67,20),('3',20,1,40),('restored',20,1,40)]:
        body=braces(src,'mega_shipyard_'+stage)
        assert int(field(body,'starbase_shipyard_capacity_add',0))==count
        assert float(field(body,'starbase_shipyard_build_speed_mult',0))==speed
        assert int(field(body,'build_time'))==(3600 if stage=='restored' else 1800)
        module=braces(body,'resources')
        assert int(field(module,'unity'))==(3200 if stage=='restored' else 2500)
        assert int(field(module,'energy'))==power
        assert int(field(module,'alloys'))==int(field(module,'food'))==(3000 if stage=='0' else 10000)
        assert 'mult = 0.5' in module and '@halved_alloy_to_food_cost_ratio' in module
    assert float(var['@halved_alloy_to_food_cost_ratio'])==1.75
    for folder,ids in [('starbase_modules',['shipyard','orbital_ring_shipyard']),('starbase_buildings',['irassian_naval_yards','capital_yards','growth_chamber','ring_growth_chamber'])]:
        src='\n'.join(clean(f) for f in (c/folder).glob('*.txt'))
        for k in ids:
            assert re.search(r'(?m)^'+k+r'\s*=\s*\{',src)
            if k!='irassian_naval_yards':
                assert re.search(r'(?ms)^'+k+r'\s*=\s*\{(?:(?!^\}).)*starbase_shipyard_capacity_add\s*=\s*'+('1' if folder=='starbase_modules' else '2'),src)
            if k.endswith('growth_chamber'):
                gated=braces(braces(src,k),'triggered_station_modifier')
                assert 'has_technology = tech_growth_chamber_2' in braces(gated,'potential')
                assert int(field(gated,'starbase_shipyard_capacity_add'))==2
    ring=braces(clean(c/'starbase_modules/00_orbital_ring_modules.txt'),'orbital_ring_shipyard')
    bonus=braces(ring,'triggered_station_modifier')
    assert 'holding = holding_orbital_assembly_complex' in braces(bonus,'potential')
    assert int(field(bonus,'starbase_shipyard_capacity_add'))==1
    assert 'job_fabricator_add' in clean(c/'inline_scripts/jobs/zone_foundry_add.txt')
    assert 'alloys = 3' in clean(c/'inline_scripts/output/foundry_output.txt')
    for name,num in [('on_monthly_pulse_country',402),('on_ship_destroyed_victim',401)]:
        assert name in clean(c/'on_actions/00_on_actions.txt')
        assert keys(get(group('on_actions')[name],'events'))==['sstew.'+str(num)]
        assert get(hidden[num],'hide_window')=='yes'
    assert not any(k.startswith('every_') for k,o,v in flatten(mods['events/sst_war_book.txt']))
    assert get(get(get(group('edicts')['sst_war_report'],'effect'),'hidden_effect'),'country_event')==[('id','=','sstew.301')]
groupassert()
def base(**kw):
    return Run(**(dict(country_uses_bio_ships=True,stock_alloys=644,flow_alloys=1.21,stock_food=45000,flow_food=310,
                        stock_minerals=11000,flow_minerals=155,flow_energy=27,stock_energy=24000,
                        every_owned_starbase=[dict(modules={'shipyard':1})],is_at_war=True,
                        has_designation=['col_wilderness_farming'])|kw))
def pick(r,name):
    r.page(304)
    r.choose(304,'sst_'+name)
def pulse(r,num=402,size=None,shipclass='shipclass_military'):
    r.d.update(is_ship_size=size,is_ship_class=shipclass)
    e=hidden[num]
    if r.test(get(e,'trigger')):r.execute(get(e,'immediate'))
def stream(r):
    x=r.page(301)
    return x['safe'],x['bind'],x['ward'],x['origin']
r=base()
assert stream(r)==(23,1,75,6)
assert r.page(301)['gap1']==27.46
pick(r,'noloss')
assert stream(r)==(1200,0,0,9) and not r.rule('war_alloys')
pick(r,'follow')
assert r.plans()==['sst_war_col_wilderness_farming_alloys']
assert keys(get(auto[r.plans()[0]],'prio_zones'))[0]=='zone_foundry_wilderness'
pick(r,'scenario_2maulers')
assert stream(r)==(11,1,150,2)
assert (r.page(303)['extra'],r.page(303)['short'])==(1,60)
pick(r,'biowing')
assert stream(r)==(8,1,270,8)
assert r.page(301)['warf']==1045.5
assert r.rule('war_alloys') and not r.rule('war_food')
pick(r,'standdown')
assert not r.rule('war_active') and not any(k.startswith('sst_war') for k in r.plans())
pick(r,'standup');pick(r,'follow')
assert stream(r)==(23,1,75,6)
for k in ['shipclass_starbase','shipclass_constructor']:pulse(r,401,'mauler_stage_3',k)
assert stream(r)==(23,1,75,6)
pulse(r,401,'weaver_stage_2');pulse(r)
pulse(r,401,'mauler_stage_1');pulse(r,401,'mauler_stage_3');pulse(r)
assert stream(r)==(8,1,270,5)
pulse(r)
assert stream(r)==(11,1,150,5)
pulse(r)
assert stream(r)==(23,1,75,6)
r.choose(301,'sst_close');assert not r.m
pulse(r,401,'unsupported','shipclass_military_special')
assert stream(r)==(1200,0,0,0) and r.page(301)['warx']==1
pulse(r,401,'mauler_stage_1');assert stream(r)==(23,1,75,5) and r.page(301)['warx']==1
r=base(country_uses_bio_ships=False,uses_standard_ship_sizes=True)
assert r.page(301)['wara']==110
pulse(r,401,'battleship')
assert (r.page(301)['warc'],r.page(301)['ward'])==(14.8,480)
r.d.update(stock_alloys=50000);assert stream(r)[:2]==(2,6)
r=base(is_ai=True)
pulse(r,401,'corvette');assert not r.m and not r.rule('war_active')
# Normal, special and paused automation. Engine designation switch remains the outer gate.
for kw,which in [({},'alloys'),({'flow_energy':-2,'stock_energy':1},'energy'),({'flow_food':50,'stock_food':190},'food'),
                 ({'flow_food':50,'stock_food':200},'alloys'),({'flow_food':50,'flow_alloys':40},'food'),
                 ({'flow_minerals':-10,'stock_minerals':50},'minerals'),
                 ({'flow_consumer_goods':-5,'stock_consumer_goods':0},'consumer_goods')]:
    r=base(has_designation=[],has_capital_urban_designation=True,**kw)
    assert r.plans()==['sst_war_capital_'+which],r.plans()
    r.d['has_building_construction']=True;assert r.plans()==[]
for kw in [dict(zones={'zone_research_wilderness':1}),dict(zones={'zone_unity_wilderness':1}),
           dict(is_at_war=False),dict(flow_alloys=40),dict(has_carrier_flag=['sst_bypass@owner']),dict(is_ai=True)]:
    r=base(**kw)
    assert len(r.plans())==1 and not r.plans()[0].startswith('sst_war'),r.plans()
r=base(num_unemployed=100)
assert not r.emergency('restore_alloys')
r.d['has_carrier_flag']=['sst_jobs@owner']
assert r.emergency('restore_alloys')
r.d['flow_alloys']=30
assert not r.emergency('restore_alloys')
def yardset(tiers,bonus,bio=True,**kw):
    megas=[dict(is_megastructure_type='mega_shipyard_'+t) for t in tiers]
    return base(country_uses_bio_ships=bio,uses_standard_ship_sizes=not bio,every_owned_megastructure=megas,
                **{'modifier:starbase_shipyard_build_speed_mult':bonus},**kw)
for tiers,bonus,lanes,n in [([],0,1,1),(['0','ruined','permanently_ruined'],0,1,1),(['1'],.33,6,6),
                          (['2'],.67,11,22),(['3'],1,21,42),(['restored'],1,21,42),(['1','3','restored'],2.33,46,138)]:
    r=yardset(tiers,bonus)
    x=r.page(305)
    assert (x['yards'],x['through'])==(lanes,n),(tiers,x)
    assert isclose(x['effective'],lanes*90*(1+bonus),abs_tol=.06)
    assert x['bonus']==round(bonus*100)
    assert x['canpay']==7 and x['funded']==min(n,7)
p=yardset(['3'],1.25).page(305)
assert p['effective']==4252.5 and p['bonus']==100 and p['speedpct']==125
p=yardset(['3'],.5).page(305)
assert p['effective']==2835 and p['speedpct']==50
p=yardset([],0).page(305)
assert [p[k] for k in ['hypoa','hypob','hypoc','fundmax','pricea','pricef','power']]==[6,22,42,7,16500,57750,-13]
assert yardset([],0,False).page(305)['pricea']==33000
p=yardset(['0','ruined','permanently_ruined'],0).page(308)
assert (p['planned'],p['wreck'],p['nummega'])==(1,1,0)
for t,pid,speed,n,power in [('ruined',309,0,42,-13),('2',310,.67,42,7),('1',311,.33,22,17),('0',312,0,6,17)]:
    r=yardset([t],speed);r.page(308)
    offered=[get(v,'name') for v in allv(ev[308],'option') if get(v,'name').startswith('sst_upgrade') and r.test(get(v,'trigger'))]
    assert len(offered)==1
    r.choose(308,offered[0])
    z=r.page(pid);assert (z['upgrade'],z['post'],z['lefta'],z['leftf'])==(n,power,-4356,27500),(t,z)
r=base(has_technology=['tech_growth_chamber_2'],
       every_owned_starbase=[dict(modules={'shipyard':3},has_starbase_building=['irassian_naval_yards']),
       dict(modules={'orbital_ring_shipyard':2},has_starbase_building=['ring_growth_chamber'])])
assert r.page(303)['local']==10
for typ,chamber in [('shipyard','growth_chamber'),('orbital_ring_shipyard','ring_growth_chamber')]:
    for upgraded in (False,True):
        station=dict(modules={typ:2},has_starbase_building=[chamber])
        calc=base(has_technology=['tech_growth_chamber_2'] if upgraded else [],
                  every_owned_starbase=[station]).page(303)
        assert calc['local']==2+2*upgraded,(typ,upgraded,calc['local'])
for overlord,owned,expected in [(False,False,2),(True,False,2),(True,True,4)]:
    station=dict(modules={'orbital_ring_shipyard':2},has_starbase_building=['irassian_naval_yards'],
                 planet={'owner.overlord':overlord,'overlord_holdings':['holding_orbital_assembly_complex'] if owned else []})
    assert base(every_owned_starbase=[station]).page(303)['local']==expected
assert base(every_owned_starbase=[dict(modules={'beastport':4},has_starbase_building=['capital_yards'])]).page(303)['local']==2
assert base(every_owned_starbase=[]).page(303)['short']==75
from tactical_checks import runner
for i in range(231,237):
    r=runner()
    x=r.page(i)
    assert x['pick']>0
    r.choose(i,'sst_set_battle')
    z=r.page(301)
    assert z['origin']==4 and z['wara']==x['need'] and z['warf']==x['supply']
# Independent literal settlements. All generated values are integer eighths for exact comparisons.
rng=Random(531)
cash_cases=0
for i in range(720):
    bio=i%2==0
    stocks=[rng.randrange(0,16000)/8 for _ in tracked]
    flows=[rng.randrange(0,800)/8 for _ in tracked]
    need=[86 if bio else 110,250 if bio else 0]+[0]*10
    if i%3==0:flows[i//3%12]=-rng.randrange(1,250)/8
    if i%4==0:stocks[0]=0
    if i%5==0:flows[0]=0;stocks[0]=need[0]*(i%15)
    model=Run(country_uses_bio_ships=bio,uses_standard_ship_sizes=not bio,
            **{'stock_'+k:v for k,v in zip(tracked,stocks)},**{'flow_'+k:v for k,v in zip(tracked,flows)})
    observed=model.page(301)
    safe=1200;binding=0
    for m in range(1,1201):
        for j,net in enumerate(flows):
            stocks[j]+=net
            if m%3==0:stocks[j]-=need[j]
            if stocks[j]<0:
                safe=m-1;binding=j+1;break
        if binding:break
    assert (observed['safe'],observed['bind'])==(safe,binding),(i,safe,binding,observed)
    cash_cases+=1
print('War checks passed. Literal settlement cases',cash_cases,'plus timing, yard stages, stacking, repairs and native automation')
