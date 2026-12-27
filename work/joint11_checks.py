"""Regressions and independent ledger for the assembled country reports."""
from modsim import Run,parse,get,ev,flatten,allv,group
from modbuild import block,package11_steps,fleet11_req,tech11_paths,tech11_rows,_jresources,game
from modcheck import expand_joint
from civil_checks import reachable
from acceptance import buildmatrix
from tech11_checks import verify_tech11
from world11_checks import verify_world11
from fleet11_checks import verify_fleet11
from random import Random
from math import isclose
n_fleet=verify_fleet11()
n_routes=verify_tech11()
n_world=verify_world11()
n_joint=0
pages=set(range(701,705))|set(range(711,714))|set(range(721,724))|set(range(731,735))
assert pages<=reachable(601) and pages<=reachable(701)
assert len(tech11_rows)==54 and len(tech11_paths)==114
assert [sum(len(x)==i for x in tech11_paths) for i in (1,2,3)]==[54,38,22]
for page in pages:
    items=list(expand_joint(get(ev[page],'immediate')))
    assert not any(k.startswith(('add_','set_country_flag','enable_','activate_','assign_','create_')) for k,_,_ in flatten(items))
    assert not any(str(v).startswith('ssw_') for k,_,v in flatten(items) if k=='which' and isinstance(v,str) and v.startswith('ssw_') and v!='ssw_flmode' and not v.startswith('ssw_live_'))
for name,run in buildmatrix():
    t=run.page(701)
    assert t['jwar']==0 and t['jact']>0 and not t['wlworkers'] and t['jpack']==0,name
    run.choose(701,'sst_jgo')
    n_joint+=1
def world(key,job,n,unemployed=None):
    u=n if unemployed is None else unemployed
    return dict(name=key,open_jobs={job:n},num_unemployed=u,can_work_specific_job=[job],
                has_available_jobs=[job],every_owned_pop_group=[dict(pop_group_size=u,is_unemployed=True,can_work_specific_job=[job])])
def exercise(d):
    global n_joint
    q=Run(**d);a=q.page(701);b=q.page(702);c=q.page(703);e=q.page(704)
    for key in ['jpaid','end_alloys','jmissing','jbuy','jexposed']:
        assert all(abs(a[key]-z[key])<.011 for z in (b,c,e)),key
    assert a['jpack']==b['jpack'] and b['jfits']==a['jfits']
    assert q.page(711)['flbest']==a['flbest'] and q.page(721)['rtbest']==a['rtbest']
    assert q.page(731)['wlworkers']==a['wlworkers']
    n_joint+=1
    return a
deficit=dict(flow_alloys=-9,flow_minerals=100,stock_trade=60,flow_trade=60,price_alloys=5,price_minerals=1)
a=exercise(deficit)
assert (a['pgroups'],a['wlforge'],a['jextra'],a['jbuy'],a['jpaid'],a['jmissing'])==(3,0,9,9,45,0)
assert a['jact']==6 and a['end_minerals']==6000
b=exercise(deficit|dict(every_owned_planet=[world('P','foundry',1000,200)]))
assert (b['wlforge'],b['wlworkers'],b['jbuy'],b['jpaid'],b['end_minerals'])==(2,200,3,15,5280)
c=exercise(deficit|dict(no_market=True,every_owned_planet=[world('P','foundry',100,0)]))
assert c['jact']==3 and c['jmissing']==540 and c['jbuy']==0 and c['jpack']==0
d=exercise(deficit|dict(flow_trade=4))
assert d['jbuy']==1 and d['jpaid']==5 and d['end_trade']==0 and d['jmissing']==480
n=exercise(dict(uses_standard_ship_sizes=True,stock_alloys=100,flow_food=5))
assert n['jsample']==1 and n['jpeacea']==100 and n['jsteadya']<0 and n['jwar']==0
# Same staffing and stock, newly eligible technology must not inject future revenue.
known=['tech_basic_science_lab_1']
q=dict(has_technology=known,flow_physics_research=98,flow_society_research=99,flow_engineering_research=100,flow_consumer_goods=20,empire_size=100)
v=exercise(q);z=exercise(q|dict(can_research_technology=['tech_administrative_ai']))
assert v['rtbest']==0 and z['rtbest']>0 and z['rtm1']==11
assert all(v[k]==z[k] for k in ['jbuy','jpaid','jmissing','end_alloys','end_trade','end_minerals','end_consumer_goods'])
q.update(can_research_technology=['tech_administrative_ai'],every_owned_planet=[world('A','physicist',100),world('B','biologist',100),world('C','engineer',100)])
s=exercise(q)
assert (s['wlworkers'],s['wllab'],s['rtm1'],s['end_consumer_goods'])==(300,3,10,930)
assert s['rtgain']>z['rtgain']
techset={t for req in fleet11_req.values() for t in req}
y=dict(uses_standard_ship_sizes=True,has_technology=techset,stock_alloys=9000,stock_rare_crystals=100,has_first_contact_dlc=True,
       every_owned_starbase=[dict(modules={'shipyard':6})])
s=exercise(y)
assert s['jship']==1 and s['flbest']>0 and s['jbalance_alloys']==9000-s['flalloys']
s=exercise(y|dict(is_at_war=True,flow_alloys=-180))
assert s['flbest']==0 and s['jpack']==0
s=exercise(dict(is_at_war=True,country_uses_bio_ships=True,stock_alloys=660,flow_alloys=19,flow_food=300,stock_food=4000,
                every_owned_starbase=[dict(modules={'shipyard':1})]))
assert s['jsteadya']==80 and s['jearlya']==-490 and s['jfirstneed']==6 and s['jact']==8
# The war goal may use more real workers than balanced mode. Its food
# reserve must survive the early lump when production is catalytic.
for catalytic,slots,stock,px in [(False,1200,4000,0),(False,0,4000,1),(True,1200,0,0),(True,100,6000,3)]:
    for mode in [0,2]:
        r=Run(is_at_war=True,country_uses_bio_ships=True,is_hive_empire=True,is_gestalt=True,
          is_catalytic_empire=catalytic,flow_minerals=200,stock_alloys=660,flow_alloys=1,
          flow_food=180,stock_food=stock,price_alloys=px,stock_trade=50,flow_trade=50,
          every_owned_starbase=[dict(modules={'shipyard':2})],every_owned_planet=[world('A','fabricator',slots)])
        r.m.update(ssw_plan_mode=mode)
        z=r.page(701)
        assert z['jguard']==int(mode==2) and z['wlforge']<=slots/100 and z['jbuy']<=10
        assert z['jearlya']==round(660+30*(1+z['jbuy']+z['wlforge']*z['py'])-1720,2)
        assert z['jearlyf']==round(stock+30*(180-z['wlforge']*z['pb']*int(catalytic))-5000,2)
        assert z['end_trade']>=0
        if catalytic and stock==0 and mode==0:
            # Explicit negative control. The balanced plan is solvent over
            # 60 months and warns correctly about a hypothetical food shock.
            assert (z['wlforge'],z['jearlyf'],z['jfront'],z['jmissing'])==(5,-950,1,0)
        else:
            assert z['jearlyf']>=0
        if catalytic and stock==0 and mode==2:
            assert (z['wlforge'],z['jguardgroups'],z['jearlyf'],z['jmissing'])==(1,-4,130,775)
        if not catalytic and slots:
            assert z['wlforge']==(6 if mode==0 else 12)
            assert z['jearlya']==(-490 if mode==0 else 50)
        n_joint+=1
# independent enumeration using ordinary integer accounting (no script syntax)
solver=parse(block(package11_steps()))
random=Random(11101)
seen=set()
for iteration in range(720):
    war=random.randrange(2)
    mode=random.randrange(4)
    stock=[random.randrange(15) for _ in _jresources]
    end=[random.randrange(25) for _ in _jresources]
    early=[random.randrange(18) for _ in range(3)]
    ship=[random.randrange(6) for _ in range(3)]+[0,0]
    mega=[random.randrange(9),random.randrange(4),0,random.randrange(9),0]
    policy=[0,0,0,random.randrange(5),0]
    recurring=[0,0,0,random.randrange(6),random.randrange(6)]
    reserve=random.randrange(3)
    r=Run(**{'stock_'+k:v for k,v in zip(_jresources,stock)})
    values=dict(jwar=war,plan_mode=mode,plan_months=60,jexposed=0,jburstdays=1,
        flnear=0,fltech=0,rtfirst=0,origin=1,pissues=0,warx=0,pickset=1,flbest=1,mgbest=1,mgvalue=1,
        paid=policy[3],bill=recurring[3]/60,overhead=recurring[4]/60,jbudget=10,mgreserve=reserve,
        flalloys=ship[0],flfood=ship[1],flcrystals=ship[2],mgalloys=mega[0],mgfood=mega[1],mgunity=mega[3],
        jearlya=early[0],jearlyf=early[1],jearlyc=early[2])
    values.update({'end_'+k:v for k,v in zip(_jresources,end)})
    r.m={'sst_'+k:v for k,v in values.items()}
    r.execute(solver)
    feasible=[0]
    for mask in range(1,8):
        price=[sum(j[i] for bit,j in [(4,mega),(2,ship),(1,policy)] if mask&bit) for i in range(5)]
        if any(s<p for s,p in zip(stock,price)):continue
        if any(end[i]<price[i]+(recurring[i] if mask&1 else 0) for i in range(5)):continue
        if war and mask&6 and any(x<y for x,y in zip(early,price)):continue
        if mask&4 and stock[0]-price[0]<reserve:continue
        feasible.append(mask)
    order=[2,4,1] if war or mode==2 else [1,4,2] if mode==1 else [4,2,1]
    expected=max(feasible,key=lambda m:(m.bit_count(),*[bool(m&i) for i in order]))
    assert (r.m['sst_jpack'],r.m['sst_jfits'])==(expected,len(feasible)-1),(iteration,expected,r.m['sst_jpack'])
    seen.add(expected);n_joint+=1
assert seen==set(range(8))
print('Verified coupled decisions',n_joint,'fleets',n_fleet,'routes',n_routes,'worlds',n_world)
