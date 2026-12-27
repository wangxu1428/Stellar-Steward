"""Independent bounded enumeration against the actual generated event bodies."""
from modsim import Run,ev,flatten,get,group,allv,parse
from modbuild import _mgdb,tech10_rows,p10moves,authorities,origins09,civics,subsets,policy,amounts
from civil_checks import reachable
from acceptance import buildmatrix
from tech10_checks import verify_tech10
from relations10_checks import verify_relations10
from mega10_checks import verify_mega10
from itertools import product
from math import ceil,isclose
from random import Random
pages=set(range(601,612))|set(range(621,625))|set(range(631,634))|set(range(641,644))
assert pages<=reachable(601)
assert {112,201,301,501,504,505,506,510,512,515,516}<=reachable(601)
assert get(get(get(group('edicts')['sst_plan'],'effect'),'hidden_effect'),'country_event')==[('id','=','sstew.701')]
assert 601 in reachable(701) and 701 in reachable(601)
assert all(not k.startswith(('add_','set_country_flag','enable_','activate_','assign_','create_')) for p in pages for k,_,_ in flatten(ev[p]))
assert {v for p in pages for k,o,v in flatten(ev[p]) if k=='which' and isinstance(v,str) and v.startswith('ssw_plan_')}=={'ssw_plan_mode','ssw_plan_months'}
assert len(tech10_rows)==47 and len({r['key'] for r in tech10_rows})==42
technology_cases=verify_tech10()
verify_mega10()
verify_relations10()
def setgoal(r,m=0,h=60):
    r.page(602);r.choose(602,'sst_goal_'+str(m))
    r.page(602);r.choose(602,'sst_period_'+str(h))
    assert r.m['ssw_plan_mode']==m and r.m['ssw_plan_months']==h
def inspect(r,goal=0,h=60):
    setgoal(r,goal,h)
    state=r.m.copy()
    t=r.page(601)
    assert 0<t['plan_first']<len(p10moves) and t['plan_next']!=t['plan_first']
    labels=[get(o,'name') for o in allv(ev[601],'option') if r.test(get(o,'trigger',[]))]
    assert sum(x.startswith('sst_plan_first_') for x in labels)==1
    assert sum(x.startswith('sst_plan_next_') for x in labels)==int(t['plan_next']>0)
    r.choose(601,'sst_plan_first_'+str(int(t['plan_first'])))
    assert r.m==state
    return t
# Structural cross product deliberately includes incompatible pairs. This
# checks menu safety and real budget decisions, not empire creation legality.
reference=list(buildmatrix())
assert len(reference)==144
for name,sim in reference:
    assert inspect(sim)['origin']==9,name
origins=[k for k,(f,d) in origins09.items() if f=='00_origins.txt']
identities=0
for idx,((base,sim),origin,m) in enumerate(product(reference[:8],origins,range(4))):
    d=sim.d|dict(has_origin=[origin],is_wilderness_empire=origin=='origin_wilderness',
           has_valid_civic=[list(civics)[idx%len(civics)]],flow_minerals=80,flow_alloys=-6,
           is_robot_empire=sim.d['is_machine_empire'],price_alloys=6,price_minerals=1,stock_trade=80,flow_trade=10)
    r=Run(**d)
    t=inspect(r,m,[60,120,240][idx%3])
    assert t['plan_first']==5 and t['pgroups']==2 and t['order_alloys']==0 and t['pleft']==0,(base,origin,m)
    identities+=1
assert identities==2048
assert inspect(Run(has_origin=['unknown'],num_owned_planets=0,empire_size=0,pop_amount=0))['origin']==9
# Compare all possible q AND production group counts independently on
# 4 recipes, 3 horizons, varying quote availability and feasible budgets.
cases=0
rng=Random(46210)
for (bot,cat,y,b),h,i in product([(False,False,3,6),(True,False,4,8),(False,True,3.75,9),(True,True,5,12)],[60,120,240],range(36)):
    feed='food' if cat else 'minerals'
    s=rng.randrange(700);n=rng.randrange(-38,4)
    f=rng.randrange(125);sf=rng.randrange(200)
    a=rng.choice([0,1,3,4,6,10]);bpx=rng.choice([1,2,3])
    cash=rng.randrange(100);flow=rng.randrange(-1,120)
    disabled=i%10==0
    r=Run(flow_alloys=n,stock_alloys=s,stock_trade=cash,flow_trade=flow,price_alloys=a,no_market=disabled,
       is_robot_empire=bot,is_catalytic_empire=cat,**{'flow_'+feed:f,'stock_'+feed:sf,'price_'+feed:bpx})
    setgoal(r,h=h)
    v=r.page(604)
    budget=max(0,min(cash,cash/h+flow))
    rows=[]
    for q in range(11):
        if q and (disabled or a==0 or q*a>budget):continue
        for g in range(1+(sf+h*f)//(h*b)):
            rows.append((max(0,-(s+h*(n+q+y*g))),q*a+g*b*(1 if disabled else bpx),q,g))
    expected=min(rows)
    actual=tuple(v[k] for k in ('pleft','pvalue','order_alloys','pgroups'))
    assert actual==expected,(cases,actual,expected)
    assert v['pspending']<=budget+.0001 and v['pcash']>=0 and v['end_'+feed]>=0
    if v['pgroups'] and v['pleft']==0:
        start=int(v['pstartby'])
        assert all(s+x*(n+v['order_alloys'])+max(0,x-start+1)*y*v['pgroups']>=-1e-6 for x in range(1,h+1))
    cases+=1
# Exactly enough currency, locked/absent price, input competition and subsidy conflicts.
r=Run(flow_food=-4,price_food=2,flow_alloys=-9,price_alloys=1,flow_trade=8,stock_trade=8,flow_minerals=100)
t=inspect(r)
assert t['order_food']==4 and t['order_alloys']==0 and t['pgroups']==3 and t['pspending']==8
assert inspect(Run(no_market=True,flow_alloys=-5,price_alloys=1))['plan_first']==4
assert inspect(Run(flow_alloys=-5,price_alloys=1,stock_trade=12,flow_trade=8))['plan_first']==6
r=Run(stock_trade=6,flow_trade=6,flow_food=-3,price_food=2,flow_unity=400,stock_unity=500,
      has_tradition=['tr_discovery_databank_uplinks'],every_owned_planet=[dict(jobs={'physicist':500})],flow_consumer_goods=30)
assert r.page(510)['pickset']>0
assert r.page(601)['pickset']==0 and r.page(609)['pickset']==0
r=Run(is_hive_empire=True,is_gestalt=True,flow_minerals=18,flow_alloys=-6,
      flow_physics_research=20,flow_society_research=10,flow_engineering_research=15)
assert r.page(513)['bestcase']>0
t=inspect(r)
assert t['pdraw']==12 and t['supply']==6 and t['bestcase']==0
r=Run(is_at_war=True,country_uses_bio_ships=True,flow_minerals=100,flow_food=300,
      stock_alloys=643.47272,flow_alloys=1.21216,every_owned_starbase=[dict(modules={'shipyard':1})])
r.page(304);r.choose(304,'sst_biowing')
poor=inspect(r)
assert poor['plan_first']==7 and poor['bind']==2 and poor['fail']==3 and poor['pgroups']==16 and poor['pleft']>0 and poor['end_food']<0
r.d['stock_food']=45456
assert inspect(r)['plan_first']==4
r.d.update(stock_minerals=11575,flow_minerals=156.824,stock_food=45456,flow_food=310.34)
for scenario,fail,short,groups,continuous,delay in [('sst_scenario_1maulers',24,0,6,10,4),('sst_scenario_2maulers',12,60,16,19,3),('sst_biowing',9,180,28,31,1)]:
    r.page(304);r.choose(304,scenario)
    t=inspect(r)
    assert [t[k] for k in ['fail','short','pgroups','psustain','pdelay']]==[fail,short,groups,continuous,delay],(scenario,t['bind'],t['pdelay'])
    for month in range(1,61):
        bal=643.47272+month*1.21216-(month//3)*t['wara']+max(0,month-delay)*groups*3
        assert bal>=0
    assert bal<groups*3
    if groups==6:
        pivot=r.page(610)
        assert (pivot['pfull'],pivot['pswitch'],pivot['pceiling'])==(6,2,3)
        for rate,order,extra in [(3,0,6),(2.99,2,5),(2,2,5),(1.99,8,3)]:
            test=Run(**(r.d|dict(stock_trade=250,flow_trade=20,price_minerals=1,price_alloys=rate)))
            test.m=r.m.copy()
            q=test.page(604)
            assert (q['order_alloys'],q['pgroups'])==(order,extra)
assert inspect(Run(is_at_war=True))['plan_first']==1
assert inspect(Run(stock_unity=2,flow_unity=-1))['plan_first']==3
assert inspect(Run(stock_influence=1,flow_influence=-1,every_relation=[dict(known=True,has_defensive_pact=['prev'])]))['plan_first']==2
assert inspect(Run(every_subject=[dict(has_loyalty=-10)]))['plan_first']==9
r=Run(country_uses_bio_ships=True,has_paragon_dlc=True,has_tradition=['tr_supremacy_adopt'],stock_food=50000,
      stock_alloys=50000,every_owned_starbase=[dict(modules={'shipyard':1})])
r.page(304);r.choose(304,'sst_scenario_2maulers')
t=inspect(r)
assert (t['plan_first'],t['pbuild'],t['pstage'],t['pfinish'],t['pbasecost'])==(8,1,51,42,50)
planets=[dict(open_jobs={'foundry':v},num_unemployed=u,name=k,has_available_jobs=['foundry'],can_work_specific_job=['foundry'])
   for k,v,u in [('A',200,40),('B',150,120),('C',500,0)]]
r=Run(every_owned_planet=planets,flow_alloys=-6,flow_minerals=100)
v=r.page(608)
assert r.targets['sst_focus']=='B' and v['pready']==160 and v['pneed']==40
r.d['every_owned_planet']=[]
assert r.page(608)['pready']==0 and not r.targets
# Balanced, research and military priorities on the same prosperous economy.
r=Run(stock_alloys=30000,flow_alloys=-1,stock_unity=5000,flow_unity=200,
      has_technology=[_mgdb[2]['tech']],every_owned_megastructure=[dict(is_megastructure_type='dyson_sphere_1')],
      flow_consumer_goods=100,flow_physics_research=140,flow_society_research=65,flow_engineering_research=70)
assert [inspect(r,m,240)['plan_first'] for m in range(3)]==[14,11,17]
r.d.update(flow_alloys=-100)
v=inspect(r,0,240)
assert v['pmega']==0 and v['mgbest']==2
print('Planner verified',identities,'structural crossings',cases,'independent allocation searches',technology_cases,'technology checks')
assert Run().page(611)['earlystatus']==0
for cat,robot,months,price,loss in product([False,True],[False,True],[60,120,240],[0,1,5],[86,172,281]):
    feed=250 if loss==86 else 500 if loss==172 else 1045.5
    r=Run(stock_alloys=660,flow_alloys=1,flow_minerals=160,stock_minerals=4000,
          stock_food=27000,flow_food=290,price_alloys=price,stock_trade=250,flow_trade=80,
          is_catalytic_empire=cat,is_robot_empire=robot,every_owned_starbase=[dict(modules={'shipyard':1})])
    r.execute(parse(policy(amounts(a=loss,f=feed,d=75),4)))
    r.m['ssw_plan_months']=months
    p=r.page(611)
    half=months//2
    y,b={(False,False):(3,6),(False,True):(4,8),(True,False):(3.75,9),(True,True):(5,12)}[cat,robot]
    def early_solvent(g):
        return all(660+m*(1+p['order_alloys']+g*y)-2*loss*(m//3)>=0 for m in range(3,half+1,3))
    minimum=next(g for g in range(100) if early_solvent(g))
    assert minimum==p['earlygoal']
    assert p['early_food']==27000+half*(290+p['order_food']-(minimum*b if cat else 0))-2*feed*(half//3)
    assert p['early_minerals']==4000+half*(160-(0 if cat else minimum*b)) and p['burstdays']==60
    assert (p['earlystatus']==3)==(min(p['early_food'],p['early_minerals'])<0)
    if (cat,robot,months,price,loss)==(False,False,60,0,86):
        assert (p['pgroups'],p['earlygoal'],p['earlygap'])==(6,12,490)
    r.choose(611,'sst_close')
print('Early loss timing verified on 108 scenarios')
