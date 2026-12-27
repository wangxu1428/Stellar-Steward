"""Exercise generated Stellaris script, including independent alternatives and the no-solution branch."""
from modsim import *
from modbuild import home,stage,db,bracket,res,lots,buy,sell,options12,desc
from versioncheck import summary,diff
from collections import defaultdict
assert __debug__,'Run without -O'
def buildmatrix():
    info=db('governments/authorities/00_authorities.txt')
    bases=re.findall(r'(?m)^(auth_\w+)\s*=\s*\{',info)
    variants={}
    for b in bases:
        for a in re.split(r'\badvanced_authority_swap\s*=\s*\{',bracket(info,b))[1:]:
            k=re.search(r'\bname\s*=\s*"(auth_\w+)"',a)[1]
            flags=re.findall(r'has_country_flag\s*=\s*(\w+)',bracket(a,'trigger'))
            mods={k:float(v) for k,v in re.findall(r'(empire_size_\w+)\s*=\s*(-?[\d.]+)',bracket(a,'modifier'))}
            trig=bracket(a,'trigger')
            is_ark='is_nomadic = yes' in trig
            extra=dict(is_nomadic=is_ark,has_origin=['origin_evolutionary_predators'] if k.endswith('evopred') else [],is_wilderness_empire='is_wilderness_empire = yes' in trig)
            key=k+('_ark' if is_ark else '')
            assert key not in variants,key
            variants[key]=(b,flags,mods,extra)
    source=db('governments/civics/00_origins.txt')
    origins=re.findall(r'(?m)^(origin_\w+)\s*=\s*\{',source)
    assert len(bases)==8 and len(variants)==72 and len(origins)==64,(len(bases),len(variants),len(origins))
    def simulate(b,flags=None,mods=None,**extra):
        m=b in ['auth_machine_intelligence','auth_ancient_machine_intelligence']
        h=b=='auth_hive_mind'
        return Run(has_authority=[b],is_machine_empire=m,is_hive_empire=h,is_gestalt=m or h,
                is_megacorp=b=='auth_corporate',has_country_flag=flags or [],**{'modifier:'+k:v for k,v in (mods or {}).items()},**extra)
    for b in bases:yield b,simulate(b)
    for k,(b,flags,mods,extra) in variants.items():yield k,simulate(b,flags,mods,**extra)
    for o in origins:
        source_o=bracket(source,o)
        required=re.search(r'authority\s*=\s*\{\s*value\s*=\s*(auth_\w+)',source_o)
        b=required[1] if required and required[1] in bases else 'auth_democratic'
        if o in ('origin_wilderness','origin_progenitor_hive'):b='auth_hive_mind'
        yield o,simulate(b,has_origin=[o],is_wilderness_empire=o=='origin_wilderness',is_nomadic='is_nomadic = yes' in source_o and 'is_nomadic = no' not in source_o)
matrix=list(buildmatrix())
for label,run in matrix:
    for i in range(7,15):
        carrier=run.page(i);msg=run.text
        country=run.page(i+100)
        assert country==carrier and msg==run.text,(label,i)
        if i==8:assert abs(country['rest'])<.001,(label,country['rest'])
        if i==12:assert 0<=country['record']<=run.d['empire_size']-50 and 0<=country['best']<=len(options12)
        if i==14:
            assert (int(country['plan'])&6)!=6 and country['leftgap']>=0
            assert abs(country['leftgap']+country['used']-country['gap'])<.001
    run.d.update(num_tradition_categories=7,num_ascension_perks=8,controlled_systems=0,num_districts=0,num_owned_planets=0,pop_amount=0,empire_size=50,**{'modifier:empire_size_pops_mult':-1.05})
    assert run.page(112)['best']==0 and run.page(114)['plan']==0
    assert run.page(113)['space']==50
def ranked(expected,**f):
    r=Run(**f);x=r.page(112)
    assert x['best']==expected,(x['best'],expected,f)
    return x
ranked(1,can_research_technology=['tech_psionic_theory'])
ranked(2)
ranked(3,is_machine_empire=True,is_gestalt=True,has_civic=['civic_machine_ota_updates'])
ranked(4,has_tradition=['tr_harmony_kinship'])
ranked(5,pop_amount=0,num_ascension_perks=8)
ranked(6,pop_amount=0,is_nomadic=True)
ranked(7,pop_amount=0,is_gestalt=True,is_machine_empire=True,num_districts=500)
ranked(8,pop_amount=0,is_gestalt=True,is_hive_empire=True,is_wilderness_empire=True,num_districts=1800)
ranked(9,pop_amount=0,has_tradition=['tr_nanotech_adopt'])
ranked(10,empire_size=1500,has_paragon_dlc=True)
ranked(11,pop_amount=0)
ranked(12,pop_amount=0,controlled_systems=200)
ranked(13,pop_amount=0,is_megacorp=True)
ranked(14,is_hive_empire=True,is_gestalt=True)
ranked(15,is_machine_empire=True,is_gestalt=True)
ranked(16,has_authority=['auth_democratic'],is_egalitarian=True)
ranked(17,custodian=True,num_active_tenets=2)
ranked(18,custodian=True,num_active_tenets=2,has_ethic=['ethic_xenophile'])
ranked(19,has_ascension_perk=['ap_force_of_will'])
ranked(20,pop_amount=400000,empire_size=2500,has_tradition=['tr_virtuality_adopt'])
ranked(21,num_districts=1200,has_tradition=['tr_cybernetics_adopt'],is_gestalt=True,is_hive_empire=True)
assert Run(has_tradition=['tr_virtuality_adopt']).page(112)['vnet']==0
assert Run(empire_size=95).page(113)['needtech']==1
assert Run(empire_size=125,**{'modifier:empire_size_penalty_mult':-1}).page(113)['needtrad']==0
for n,(c,p) in enumerate([(2.5,7),(5,15),(10,30),(0,0)]):
    t=Run(custodian=True,num_active_tenets=n,has_ethic=['ethic_xenophile'])
    q=t.page(111)
    assert q['roomc']==c and q['roomp']==p
    q=t.page(114)
    assert q['gainp']==p and q['gainc']==0
    t.d.update(has_active_tenet=['tenet_pluralism'])
    q=t.page(114)
    assert q['gainp']==0 and q['gainc']==c
    t.d.update(has_active_tenet=['tenet_pluralism','tenet_civility'])
    q=t.page(114)
    assert q['gainc']==0 and q['gainp']==0
case={'modifier:empire_size_pops_mult':-.9,'has_ethic':['ethic_absolute_pacifist'],'has_menace_perk':['menp_force_of_will_dominion'],'has_authority':['auth_democratic'],'has_country_flag':['bio_cloning'],'has_tradition':['tr_domination_finish','tr_harmony_kinship'],'has_technology':['tech_psionic_theory'],'has_purity_imperfection_remediation_tradition':True,'empire_size':500}
r=Run(**case,custodian=True,num_active_tenets=2)
q=r.page(114)
assert q['plan']==4 and q['leftgap']==0 and q['popsave']==50 and q['postsize']==450
r.d.update(custodian=False)
assert r.page(114)['plan']==0 and r.page(114)['leftgap']==10
r.d.update(custodian=True,num_active_tenets=3)
assert r.page(114)['plan']==0
assert Run(num_tradition_categories=6).page(114)['used']==5
assert Run(num_tradition_categories=6,has_tradition=['tr_domination_adopt']).page(114)['used']==10
assert Run(num_tradition_categories=7).page(114)['used']==0
assert Run(has_origin=['origin_mindwardens'],can_research_technology=['tech_psionic_theory']).page(109)['availpsi']==0
# Shared budget and missing quotes, including the second page.
r=Run(stock_trade=60,flow_trade=0,flow_minerals=-30,price_minerals=2,flow_food=-3,price_food=2,flow_sr_zro=-1,price_sr_zro=30,flow_alloys=30)
a=r.page(3);b=r.page(6)
assert a['spent']==b['spent']==10 and a['order1']==2 and a['order2']==3 and b['order9']==0 and a['order4']==-16
assert Run(flow_minerals=-5,stock_trade=60).page(3)['order1']==0
assert Run(stock_trade=1200,flow_energy=-90,price_energy=1).page(3)['order0']==42
assert Run(stock_trade=1200,flow_energy=-90,price_energy=1).page(3)['post0']==-288
assert Run(price_food=1,flow_food=-3,stock_trade=80,flow_trade=-20).page(3)['order2']==0
for j in range(100):
    d=dict(stock_trade=random.randint(0,900),flow_trade=random.randint(-50,100))
    for i,item in enumerate(res):
        d.update({'flow_'+item:random.randint(-200,200),'stock_'+item:random.randint(0,300),'price_'+item:random.randint(1,70)})
    r=Run(**d);q=r.page(3);h=r.page(6)
    cost=0
    for i,item in enumerate(res):
        o=q['order'+str(i)]
        assert o==h['order'+str(i)] and -sell[i]<=o<=buy[i]
        if o<0:assert d['flow_'+item]>=-o
        else:cost+=o*d['price_'+item]
    assert cost==q['spent']==h['spent'] and cost<=q['budget']+.005
# Native template checks separate from resource maths.
source_dir=game/'common/colony_automation'
assert set(f.name for f in source_dir.glob('*.txt'))==set(f.name for f in (root/'common/colony_automation').glob('*.txt'))
specnames=re.findall(r'has_designation = (col_\w+)',db('colony_automation/00_wilderness_automation.txt'))
for code in specnames+['col_resort','col_pleasure','col_penal','col_slave']:
    r=Run(has_designation=[code],is_wilderness_empire=code.startswith('col_wilderness'))
    assert len(r.plans())==1,(code,r.plans())
    r.d.update(has_building_construction=True)
    assert not r.plans(),code
    r.d.update(is_ai=True)
    assert r.plans()
t=Run(has_urban_designation=True,has_trade_designation=True)
assert t.plans()==['sst_normal_trade']
definitions=set()
for f in (game/'common/scripted_triggers').rglob('*.txt'):
    definitions.update(re.findall(r'(?m)^(\w+)\s*=\s*\{',read(f)))
assert all(k in definitions for k,op,v in flats if k.endswith('_upkeep_affordable'))
for k,folder in [('has_authority','governments/authorities'),('has_civic','governments/civics'),('has_valid_civic','governments/civics'),('has_technology','technology'),('has_ethic','ethics'),('has_active_tenet','ideologies/tenets'),('has_menace_perk','menace_perks'),('has_ascension_perk','ascension_perks'),('has_designation','colony_types')]:
    defs=set()
    for f in (game/'common'/folder).rglob('*.txt'):defs.update(re.findall(r'(?m)^\s*(\w+)\s*=\s*\{',read(f)))
    missing={v for x,op,v in flats if x==k and isinstance(v,str)}-defs
    assert not missing,(k,missing)
def reach(start):
    visited=set();todo=[start]
    while todo:
        i=todo.pop()
        if i in visited:continue
        visited.add(i)
        for k,op,v in flatten(ev[i]):
            if k in ('country_event','carrier_event'):todo.append(int(get(v,'id').split('.')[-1]))
    return visited
planet_pages=set(range(1,15))|{16}
assert reach(1)==set(ev) and reach(112)==set(range(107,115))
assert reach(1001)==reach(1201)==set(ev)-planet_pages
# The on-planet decision has two explicit owner transitions. Require every
# other edge in the original local group to remain in carrier scope.
for i in planet_pages:
    transfers=[v for k,op,v in flatten(ev[i]) if k=='country_event']
    assert [get(v,'id') for v in transfers]==(['sstew.1001','sstew.1201'] if i==1 else [])
    assert all(any(child in allv(obj,'country_event') for key,_,obj in flatten(ev[i])
                   if key=='owner' and isinstance(obj,list)) for child in transfers)
    assert all(int(get(v,'id').split('.')[-1]) in planet_pages for k,op,v in flatten(ev[i]) if k=='carrier_event')
assert reach(201)==ship_pages
from hulls import rejected,volley
assert [plans[k].cost['alloys'] for k in plans]==[110,125,154,173,203,1035,1023,412,3519,3529,76,108,110,154,110,76]
assert plans['c1'].cost['rare_crystals']==4 and plans['b1'].cost['rare_crystals']==14.8 and plans['bio'].cost['food']==210
assert [int(p.scores[0][1]) for p in plans.values()]==[10,4,20,45,75,150,140,60,17,7,12,10,10,20,10,7]
assert plans['biop'].cost['food']==227.5 and [p[1] for p in plans['biop'].scores]==[7,12,14]
assert rejected[0][1]==-5 and volley(1,.6,.5)==19.5
for k,p in plans.items():
    sc=dict(uses_standard_ship_sizes=not p.bio,country_uses_bio_ships=p.bio,has_first_contact_dlc=True,has_biogenesis_dlc=True,has_technology=p.req,stock_alloys=100000,stock_rare_crystals=30,stock_food=210)
    page=preview[k]
    r=Run(**sc)
    def may(x):return any(get(o,'name')=='sst_add_'+k and x.test(get(o,'trigger')) for o in allv(ev[page],'option'))
    z=r.page(page)
    assert z['miss']==0 and may(r) and 'designs' not in r.d
    if k=='bio':assert z['ships']==1
    if k=='b1':assert z['ships']==2
    r.choose(page,'sst_close')
    assert 'designs' not in r.d and p.flag not in r.d.get('has_country_flag',[])
    r.page(page);r.choose(page,'sst_add_'+k)
    assert r.d['designs']==[p.name] and not may(r) and r.page(page)['miss']==-2
    assert not may(Run(**(sc|dict(is_ai=True)))) and not may(Run(**(sc|dict(country_uses_bio_ships=not p.bio))))
    if k.startswith('f'):assert not may(Run(**(sc|dict(has_first_contact_dlc=False))))
    if k=='b1':
        assert not may(Run(**sc,has_global_flag=['ghost_signal_3_flag'])) and not may(Run(**sc,has_policy_flag=['ai_outlawed']))
    for j,t in enumerate(p.req,1):
        x=Run(**(sc|dict(has_technology=[a for a in p.req if a!=t])))
        assert x.page(page)['miss']==j and not may(x)
    race=Run(**sc)
    race.page(page)
    race.d['has_technology']=[]
    race.execute(get(next(o for o in allv(ev[page],'option') if get(o,'name')=='sst_add_'+k),'hidden_effect'))
    assert 'designs' not in race.d and not race.m
alltech=set(t for p in plans.values() for t in p.req)
for lang in ('simp_chinese','english'):
    labels=set()
    for file in (game/'localisation'/lang).rglob('*.yml'):
        labels.update(re.findall(r'(?m)^\s*(tech_\w+)\s*:',file.read_text('utf-8-sig',errors='replace')))
    assert not alltech-labels,(lang,alltech-labels)
for code,d,now,safe in [
    ('m1',dict(stock_alloys=1100,flow_alloys=-55),10,7),
    ('m1',dict(stock_alloys=220,flow_alloys=2500),2,2),
    ('m1',dict(stock_alloys=220,flow_alloys=-37),2,0),
    ('c1',dict(stock_alloys=10000,stock_rare_crystals=20,flow_rare_crystals=-2),5,2),
    ('bio',dict(stock_alloys=1000,stock_food=630,flow_food=-35),3,2),
    ('bio',dict(stock_alloys=152,stock_food=2100,flow_food=0),2,2)]:
    z=Run(**d).page(preview[code])
    assert (z['ships'],z['safe'])==(now,safe)
z=Run(stock_alloys=340,flow_alloys=-20,uses_standard_ship_sizes=True,has_technology=alltech).page(202)
assert [z[s] for s in ('stash','winner','vm1','vm3')]==[220,1,78,68.25]
for stock in (0,109,110,124,125,153,154,220,250,309,462,1000,1050,50000):
    for tier in (0,1,2,3):
        tech=alltech-{f'tech_missiles_{i}' for i in range(tier+1,4)}
        x=Run(stock_alloys=stock,has_technology=tech,uses_standard_ship_sizes=True).page(202)
        expectation=[0]+[round(stock//c*base*.65,2) if j<=tier else 0 for j,(c,base) in enumerate([(110,60),(125,79.5),(154,105)],1)]
        assert x['winner']==expectation.index(max(expectation)),(stock,tier,x)
        assert abs(max(expectation)-x['top'])<=.011
print('Passed 16 blueprint round trips, per-tech lockouts, 56 fleet budgets, confirmation, stale state and duplicates')
gfx=read(game/'interface/eventpictures.gfx')
for e in ev.values():assert '"'+get(e,'picture')+'"' in gfx
assert not diff({'a':1},{'a':1}) and diff({'a':1},{'a':2})==['a']
for value in [0,1,2,3,4,5]:
    x=Run(flow_unity=500,stock_unity=100000 if value%2 else 0,num_ascension_perk_slots=value)
    a=x.page(5)
    if value>=3:assert ('可优先飞升' in x.text)==(a['billwait']>=a['ascwait'])
print('Passed structural scenarios',len(matrix),'(8 base, 72 swaps, 64 origin IDs),',len(options12),'ranking wins and 100 multi-resource simulations')
