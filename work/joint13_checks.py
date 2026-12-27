"""Regression checks for the 0.13 read-only country program."""
from modsim import Run,parse,get,ev,flatten
from modbuild import (game,tech12_rows,tech11_rows,draw13_rows,dt12_index,growth13_calc,joint13_rank,
                      block,subjects09,_bditems,fp13_pool)
from modcheck import expand_joint
from civil_checks import reachable
from move13_checks import verify_move13
from draw13_checks import verify_draw13
from build13_checks import verify_build13
from random import Random
from math import isclose,ceil
import re
n_move=verify_move13()
n_draw=verify_draw13()
n_build=verify_build13()
pages={901,902}|set(range(911,914))|set(range(921,925))|set(range(931,934))|set(range(941,944))|set(range(951,958))|set(range(961,964))
assert pages<=reachable(701) and pages<=reachable(901)
for page in pages:
    body=list(expand_joint(get(ev[page],'immediate')))
    assert not any(k.startswith(('add_','set_country_flag','enable_','activate_','assign_','create_','resettle_')) for k,_,_ in flatten(body))
for lang in ('simp_chinese','english'):
    available=set()
    for path in (game/'localisation'/lang).rglob('*.yml'):
        available.update(re.findall(r'(?m)^\s*(\w+):',path.read_text('utf-8-sig')))
    required={r['key'] for r,t in zip(tech12_rows,draw13_rows) if r['cost']>0 and t['weight']>0 and not r['flags']&3}
    assert not required-available,(lang,required-available)
n_growth=0
seed=Random(109331)
program=parse(block(growth13_calc()))
def scenario(overrides=None,config=None):
    global n_growth
    n_growth+=1
    cfg=dict(has_technology=['tech_colonization_1','tech_hyper_drive_1'],num_owned_planets=3,flow_unity=100)
    cfg.update({'stock_'+k:5000 for k in ['energy','alloys','food','minerals','consumer_goods']})
    cfg.update(config or {})
    q=Run(**cfg)
    y=dict(jfleta=0,effective=180,ward=0,factor=1,jwar=0,warx=0,jfront=0,pissues=0,
            jearlya=5000,jearlyf=5000,jflalloys=0,jflfood=0,jmega=0,mgalloys=0,mgfood=0,jbalance_alloys=5000,jbalance_food=5000,
            end_energy=5000,end_minerals=5000,end_consumer_goods=5000,jed=0,bill=0,
            plan_months=240,techmul=1,tradmul=1,tech=1,trad=1,impact=1,add=20,mul=1,
            size=100,taxable=0,ttflow0=100,ttflow1=100,ttflow2=100)
    y.update({'plan_price_'+k:v for k,v in zip(('alloys','minerals','energy','food','consumer_goods'),(4,1,1,1,2))})
    y.update(overrides or {})
    q.m={'sst_'+k:v for k,v in y.items()}
    q.execute(program)
    return {k[4:]:v for k,v in q.m.items() if k.startswith('sst_xp')}
x=scenario()
assert [x[k] for k in ('xpal','xpfo','xpmi','xpcg','xpen','xpmaint','xpstart','xpcost','xpflag','xpnet240')]==[200,200,0,200,0,278,52,1678,6,578]
assert scenario(dict(plan_months=120))['xpflag']==5
assert scenario(dict(effective=0))['xpflag']==2
assert scenario(dict(jwar=1,jearlya=199,jearlyf=200))['xpflag']==3
assert scenario(dict(jflalloys=4801))['xpflag']==3
assert scenario(dict(jflalloys=4500,jmega=1,mgalloys=300))['xpflag']==6
assert scenario(config={'modifier:planet_colony_development_speed_mult':.5})['xpstart']==41
for k in ('is_nomadic','is_wilderness_empire','is_guided_sapience_empire'):
    assert scenario(config={k:True})['xpflag']==1
for cfg,expected in [
 (dict(country_uses_bio_ships=True,is_hive_empire=True,is_gestalt=True),(100,850,0,0,0)),
 (dict(is_hive_empire=True,is_gestalt=True,is_lithoid_empire=True),(200,0,500,0,0)),
 (dict(is_hive_empire=True,is_gestalt=True,is_infernal_empire=True),(300,0,0,0,400)),
 (dict(is_robot_empire=True,is_gestalt=True,is_virtual_empire=True),(100,0,0,0,700)),
 (dict(has_origin=['origin_synthetic_fertility']),(200,0,0,200,200))]:
    t=scenario(config=cfg)
    assert tuple(t['xp'+v] for v in ('al','fo','mi','cg','en'))==expected
for _ in range(256):
    E=seed.randint(45,340); C=seed.choice([0,10,17,20,32]);mul=seed.choice([.8,1,1.2])
    worlds=seed.randint(1,15);virt=seed.randrange(2);delay=seed.randint(0,18)
    tech,trad,imp=[seed.choice([.5,1,1.2]) for _ in range(3)]
    H=seed.choice([60,120,240]);pop=seed.choice([0,.5,1])
    base=lambda v,delta:1+max(E+delta-100,0)*.002*v*imp
    r=scenario(dict(size=E,add=C*mul,mul=mul,taxable=max(E-100,0),impact=imp,tech=tech,trad=trad,
             techmul=base(tech,0),tradmul=base(trad,0),plan_months=H,jfleta=delay),
             {'modifier:empire_size_pops_mult':pop-1,'num_owned_planets':worlds,
              'has_tradition':['tr_virtuality_1'] if virt else []})
    assert r['xpstart']==52+delay and isclose(r['xpdelta'],(C+.5*pop)*mul)
    for j,rate,v in [('r',300,tech),('u',100,trad)]:
        delta=(C+.5*pop)*mul
        new=base(v,delta)
        wf=1-virt*10/(175-10*worlds)
        after=r['xp'+j+'need']
        if H<=52+delay:assert after==-1
        else:
            target=H*rate/base(v,0)
            result=sum((rate/base(v,0) if month<=18+delay else (rate*wf+(after if month>52+delay else 0))/new) for month in range(1,H+1))
            assert isclose(result,target,rel_tol=1e-10),(result,target)
            assert isclose(r['xpcut']*(H-52-delay),1678)
n_joined=0
def joint(d,mode=0,h=60):
    global n_joined
    r=Run(**d);r.m.update(ssw_plan_mode=mode,ssw_plan_months=h)
    a=r.page(701)
    b=r.page(901)
    dest={'sst_lgnext':b['lgact']}
    r.choose(901,'sst_lgnext')
    c=r.page(902)
    for k in ['jpack','jflbest','rtfirst','wlworkers','jbuy']:
        assert a[k]==b[k]==c[k],k
    for k in ('lgact','lgselect','lgremain','lgscore'):
        assert b[k]==c[k]
    r.choose(902,'sst_close')
    assert r.m==dict(ssw_plan_mode=mode,ssw_plan_months=h)
    n_joined+=1
    return b
common=dict(is_colony=True,is_controlled_by='owner',sapient_pop_amount=250)
person=dict(is_sapient=True,is_unemployed=True,is_pop_category='worker',pop_group_size=100,can_work_specific_job=['foundry'])
source=dict(common,name='Donor',num_unemployed=100,free_jobs=0,colony_age=61,every_owned_pop_group=[person])
dest=dict(common,name='Receiver',num_unemployed=0,free_housing=100,habitability=.8,
          can_colony_receive_auto_migration=True,has_available_jobs=['foundry'],open_jobs={'foundry':100})
d=dict(type='default',flow_alloys=-3,flow_minerals=100,no_market=True,stock_energy=100,stock_unity=10,
           has_policy_flag=['resettlement_allowed'],every_owned_planet=[source,dest])
r=joint(d)
assert (r['lgact'],r['mvok'],r['lgremain'],r['mvgain'],r['wlworkers'])==(2,1,3,177,0)
assert joint(d|dict(stock_unity=9))['lgact']==4
assert joint(d|dict(has_policy_flag=[]))['lgact']==4
mine=dict(name='Ore',uses_district_set=['standard'],free_districts={'any':1,'district_mining':1},num_unemployed=200,
    every_owned_pop_group=[dict(is_unemployed=True,pop_group_size=200,can_work_specific_job=['miner'])])
r=joint(dict(uses_standard_ship_sizes=True,stock_minerals=3000,stock_energy=1000,
    has_technology=['tech_mechanized_mining'],every_owned_planet=[mine]))
assert (r['lgact'],r['bdvalue'],r['bdbest'])==(3,64,1),(r['lgact'],r['bdvalue'],r['bdbest'])
colony=dict(uses_standard_ship_sizes=True,has_technology=['tech_colonization_1','tech_hyper_drive_1'],
    every_owned_starbase=[dict(modules={'shipyard':2})],stock_energy=4000,stock_food=4000,stock_alloys=4000,stock_consumer_goods=4000)
assert joint(colony,h=240)['lgact']==7
assert joint(colony,h=120)['lgact']!=7
assert joint(colony|dict(is_wilderness_empire=True),h=240)['lgact']!=7
assert joint(colony|dict(has_tradition=['tr_virtuality_1']),h=240)['lgact']==11
for d in (dict(),colony,dict(is_at_war=True,uses_standard_ship_sizes=True)):
    for j in range(4):
        r=joint(d,j,seed.choice([60,120,240]))
        assert r['lgact']>0
n_cards=0
for a in range(3):
    for i in range(10):
        known={t['key'] for t in tech12_rows if seed.random()<.6}
        active={t['key'] for t in tech12_rows if seed.random()<.05 and t['key'] not in known}
        offers={t['key'] for t in tech12_rows if seed.random()<.12}
        r=Run(has_technology=known,is_researching_technology=active,can_research_technology=offers,
              country_uses_bio_ships=bool(i%2),flow_engineering_research=50,flow_society_research=50,flow_physics_research=50)
        z=r.page(961+a)
        if z['fpbest']:
            ix=int(z['fpbest'])-1;row=tech12_rows[ix]
            assert row['key'] in offers-known-active
            assert (1 if draw13_rows[ix]['shift'] and i%2 else subjects09.index(row['area']))==a
            def ready(t,ks):
                return set(t['pre'])<=ks and all(set(g)&ks for g in t['anypre'])
            opened=sum(1 for t in tech12_rows if t['key'] not in known and not ready(t,known) and ready(t,known|{row['key']}))
            assert opened==z['fpopened']
            assert '$'+row['key']+'$' in r.text
        r.choose(961+a,'sst_close')
        n_cards+=1
print('Coupled 13',n_move,n_build,n_draw,n_growth,n_joined,n_cards)
