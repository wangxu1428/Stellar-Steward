"""Independent finite search and coverage checks of native strategy pages."""
from modsim import Run,ev,allv,get,keys,group,mods,flatten
from modbuild import (game,origins09,authorities,civics,labels09,track_calc,route_defs,prereq09,all_edicts09,bases09,
                      subsets,allocations,tech09,db,bracket,tag,home)
from itertools import combinations,product
from random import Random
import math,re,collections
def reachable(i):
    seen=set();todo=[i]
    while todo:
        a=todo.pop()
        if a in seen:continue
        seen.add(a)
        todo.extend(int(get(v,'id').split('.')[-1]) for k,o,v in flatten(ev[a]) if k in ('carrier_event','country_event'))
    return seen
newpages=set(range(501,508))|set(range(510,517))
assert reachable(501)&newpages==newpages
assert {112,301}<=reachable(501)
assert all(not k.startswith(('add_','set_country_flag','enable_','activate_','assign_','create_')) for i in newpages|{16} for k,o,v in flatten(ev[i]))
assert get(get(get(group('edicts')['sst_strategy'],'effect'),'hidden_effect'),'country_event')==[('id','=','sstew.501')]
assert len(origins09)==80 and sum(f=='00_origins.txt' for f,v in origins09.values())==64
assert len(civics)==292 and len(authorities)==8
assert len({a for a in origins09 if a in civics})==0
for k in origins09:
    r=Run(has_origin=[k]);r.page(502)
    assert r.text.removeprefix('§Y').startswith(tag(k)),(k,r.text)
for k in authorities:
    r=Run(has_authority=[k]);r.page(501)
    assert r.text.startswith(tag(k)),(k,r.text)
for k in civics:
    r=Run(has_valid_civic=[k]);r.page(502)
    opts=[get(o,'name') for o in allv(ev[502],'option') if get(o,'name').startswith('sst_civic') and r.test(get(o,'trigger',[]))]
    assert len(opts)==1
    r.choose(502,opts[0]);r.page(503)
    assert r.text.startswith(tag(k)) and 'ssw_civic' not in r.m
r=Run(has_authority=['auth_hive_mind'],has_origin=['origin_wilderness'],has_valid_civic=['civic_hive_bodysnatcher','civic_hive_one_mind'])
assert r.page(501)['valid']==2
assert civics['civic_hive_one_mind'][1]['country_unity_produces_mult']==.15
for i,k in enumerate(route_defs):
    assert Run(has_tradition=['tr_'+k+'_adopt']).page(504)['path'+str(i)]==2
    assert Run(has_tradition=['tr_'+k+'_adopt','tr_'+k+'_finish']).page(504)['path'+str(i)]==3
for k in ['is_machine_empire','is_individual_machine']:
    r=Run(has_machine_age_dlc=True,**{k:True})
    assert all(r.page(504)['path'+str(i)]==1 for i in range(3))
    r.d['has_tradition']=['tr_virtuality_adopt']
    assert [r.page(504)['path'+str(i)] for i in range(3)]==[2,0,0]
    r.d.update(has_tradition=[],has_psionic_ascension=True)
    assert all(r.page(504)['path'+str(i)]==0 for i in range(3))
r=Run(is_wilderness_empire=True,is_gestalt=True,is_hive_empire=True,has_genetic_ascension=True,has_biogenesis_dlc=True)
assert [r.page(504)['path'+str(i)] for i in range(12)]==[0,0,0,1,1,1,0,0,0,0,0,0]
rules=db('script_values/04_script_values_machine_age.txt')
assert 'base = 0.75' in bracket(rules,'virtuality_concentrated_production_mult') and 'mult = 0.10' in bracket(rules,'virtuality_concentrated_production_mult')
assert 'empire_size_colonies_mult = 1' in bracket(db('traditions/01_virtuality.txt'),'tr_virtuality_2')
assert 'mult = trigger:empire_sprawl_over_cap' in bracket(db('script_values/00_script_values.txt'),'edict_size_effect')
for e in all_edicts09:
    body=bracket(db('edicts/00_edicts.txt'),e)
    assert ('@Edict1Cost' if e=='fleet_supremacy' else '@Edict3Cost') in bracket(body,'upkeep')
    assert body.count('multiplier = value:edict_size_effect')==2
techdefs=set(re.findall(r'(?m)^(tech_\w+)\s*=\s*\{','\n'.join(db('technology/'+f) for f in ('00_phys_tech.txt','00_eng_tech.txt','00_soc_tech.txt','00_megastructures.txt'))))
assert set(tech09)<=techdefs
for n,x in [(2,55),(5,25),(7,5),(8,-5),(17,-95)]:
    z=Run(num_owned_planets=n).page(505)
    assert z['wf']==x and z['wfnext']==x-10 and z['venergy']==round(n*.1,1)
    if n==17:assert z['threshold']==-1
frontiers=0
for n,sz,dc in product(range(1,17),[50,95,100,217,400,900],[-.5,0,1]):
    t=Run(num_owned_planets=n,empire_size=sz,**{'modifier:empire_size_colonies_mult':dc}).page(505)
    def penalty(value):return 1+max(0,value-100)*.002
    current=n*100*(1.75-n*.10)/penalty(sz)
    for delta in [-.01,.01]:
        hypothetical=(n*100+t['threshold']+delta)*(1.75-(n+1)*.1)/penalty(sz+20*(1+dc))
        assert (hypothetical>current)==(delta>0)
    frontiers+=1
def leader(cls,l,**kwargs):
    return dict(leader_class=cls,has_total_skill=l,is_idle=True)|kwargs
pool=[leader('official',8,is_councilor=True),leader('official',6,is_ruler=True),leader('official',9,is_idle=False),
      leader('scientist',4),leader('official',2),leader('official',5),leader('commander',7)]
r=Run(leader=leader('official',3),every_owned_leader=pool,has_total_skill=90)
z=r.page(16)
assert [z[k] for k in ('incumbent','off','sci','countoff','countsci','economyoff','researchsci','economysci','popsizesci')]==[3,5,4,2,1,4,8,-6,-2]
assert Run().page(16)['incumbent']==0
assert Run(every_owned_leader=pool[::-1]).page(506)['off']==5
assert 'planet_jobs_alloys_produces_mult = @planet_job_mult' in bracket(db('static_modifiers/00_static_modifiers.txt'),'skill_official_colony_governor')
assert 'researcher_jobs_bonus_workforce_mult = @planet_job_mult' in bracket(db('static_modifiers/00_static_modifiers.txt'),'skill_scientist_colony_governor')
for key,value in [('planet_job_mult','0.02'),('sector_job_mult','0.01'),('planet_empire_size','-0.02'),('sector_empire_size','-0.01')]:
    assert '@'+key+' = '+value in db('scripted_variables/00_scripted_variables.txt')
rng=Random(909)
labcases=0
for _ in range(140):
    flow=[rng.randrange(15,120) for j in range(3)]
    mods=[rng.choice([-.25,0,.25,.5]) for j in range(3)]
    area=['physics','society','engineering']
    r=Run(empire_size=100,flow_consumer_goods=5,**{'modifier:all_technology_research_speed':.25},
      **{'flow_'+a+'_research':v for a,v in zip(area,flow)},
      **{'modifier:country_'+a+'_tech_research_speed':v for a,v in zip(area,mods)})
    z=r.page(513)
    def result(x):
        rates=[(v+3*k)*(1.25+m) for v,k,m in zip(flow,x,mods)]
        return min(rates),sum(rates)
    expected=max(result(x) for x in product(range(4),repeat=3) if sum(x)==3)
    assert result(allocations[int(z['bestcase'])-1])==expected
    labcases+=1
assert Run(is_gestalt=True,is_machine_empire=True,flow_energy=8).page(513)['bestcase']==0
assert Run(is_gestalt=True,is_hive_empire=True,flow_minerals=11).page(513)['missing']==1
assert Run(flow_consumer_goods=4).page(513)['missing']==.5
s=Run(empire_size=217,flow_society_research=100,**{'modifier:all_technology_research_speed':.05,'modifier:country_society_tech_research_speed':.15}).page(512)
assert s['pct1']==20 and s['eff1']==round(120/1.234,2)
assert Run(has_technology=[tech09[0]],can_research_technology=[tech09[1]]).page(514)['tech0']==2
assert Run(can_research_technology=[tech09[1]]).page(514)['tech1']==1
edcases=0
# Independent oracle over bit masks. Budget, unlocks, staff and active statuses are varied separately.
for it in range(180):
    sz=rng.choice([50,100,150,200])
    cash=rng.randrange(0,250);monthly=rng.randrange(0,170);trade=rng.randrange(0,18)
    startup=rng.choice([0,.25]);maintenance=rng.choice([0,-.25])
    jobs=[rng.choice([0,100,200,500]) for i in range(6)]
    jobs[4]=1
    active={j for j in range(6) if rng.randrange(7)==0}
    known={j for j in range(6) if rng.randrange(5)!=0}
    r=Run(empire_size=sz,uses_standard_ship_sizes=True,flow_energy=-1,flow_minerals=-1,flow_food=-1,flow_alloys=0,
          stock_energy=500,stock_food=500,stock_minerals=500,stock_consumer_goods=100,flow_unity=monthly,stock_unity=cash,flow_trade=trade,
          has_technology=[prereq09[j] for j in known if j!=5],has_tradition=[prereq09[5]] if 5 in known else [],
          has_edict=[bases09[j] for j in active],every_owned_starbase=[dict(modules={'shipyard':1})],
          every_owned_planet=[dict(jobs=dict(technician=jobs[0],farmer=jobs[1],miner=jobs[2])),
                              dict(jobs=dict(foundry=jobs[3],engineer=jobs[5]))],
          **{'modifier:edicts_cost_mult':startup,'modifier:edicts_upkeep_mult':maintenance})
    r.page(304);r.choose(304,'sst_scenario_2corvettes')
    z=r.page(510)
    options={}
    for mask in range(64):
        flags=[(mask>>j)&1 for j in range(6)]
        seq=tuple(j for j,b in enumerate(flags) if b)
        if any(j in active or j not in known or jobs[j]==0 for j in seq):continue
        cost=sum(10 if j==4 else 30 for j in seq)*max(1,sz/100)
        overhead=sum(jobs[j]*(.005 if j<3 else .01) for j in seq if j!=4)
        if cost*(1+startup)>cash or cost*(1+maintenance)>monthly or overhead>trade:continue
        options[seq]=(sum(flags[:5]),sum(flags),flags)
    expected=max(options,key=options.get)
    chosen=subsets[int(z['pickset'])-1] if z['pickset'] else ()
    assert chosen==expected,(it,expected,chosen,z)
    edcases+=1
r=Run(is_wilderness_empire=True,has_technology=prereq09[:5],has_edict=['forge_subsidies_wilderness'],has_tradition=[prereq09[5]],
      every_owned_planet=[dict(jobs={'fabricator':0,'calculator_engineer':500})])
assert r.page(510)['status3']==4 and r.page(510)['status5']==3
for rob,cat,output,cost in [(False,False,3,6),(True,False,4,8),(False,True,3.75,9),(True,True,5,12)]:
    for net in [-3,0,1,15,35]:
        r=Run(is_robot_empire=rob,is_catalytic_empire=cat,country_uses_bio_ships=True,flow_alloys=net,flow_minerals=160,flow_food=1000)
        z=r.page(515)
        need=max(0,math.ceil((86-3*net)/(output*3)))
        assert z['target']==need and z['draw']==need*cost
r=Run(is_hive_empire=True,is_gestalt=True,country_uses_bio_ships=True,flow_alloys=1.21,flow_minerals=156.8,flow_food=310)
assert r.page(515)['labroom']==84.8
print('Strategy: 380 identity entries, 12 trees, virtual thresholds',frontiers,'edict masks',edcases,'lab allocations',labcases)
wild=Run(is_wilderness_empire=True,empire_size=217,flow_unity=300,**{'modifier:empire_size_mult':-.05,'modifier:empire_size_penalty_mult':-.25,'modifier:empire_size_colonies_mult':.6,'modifier:empire_size_districts_mult':1.95})
result=wild.page(516)
assert (result['colgrowth'],result['tenmore'],result['gaptech'])==(30.4,44.41,5.67)
assert 'Wilderness' in wild.text or '荒野' in wild.text
wildbranch=db('inline_scripts/traditions/tr_purity_imperfection_remediation_wilderness')
assert 'empire_size_pops_mult' not in wildbranch and 'tr_purity_imperfection_remediation_wilderness_tt' in wildbranch
