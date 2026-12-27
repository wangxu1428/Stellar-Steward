"""Fixtures for the six on-demand country pages. No save or running game required."""
def verify_crisis14():
    from modbuild import plans,cq14_topics,cq14_areas
    from modsim import Run,ev,get,allv
    cases=0
    base=dict(uses_standard_ship_sizes=True,flow_alloys=8,flow_food=4,max_naval_capacity=50,used_naval_capacity_integer=40)
    bio=dict(country_uses_bio_ships=True,uses_standard_ship_sizes=False,has_biogenesis_dlc=True)
    def page(i,**kw):
        nonlocal cases
        r=Run(**{**base,**kw})
        r.m={'ssw_plan_mode':2}
        v=r.page(i)
        assert all(k.startswith('cq') for k in v),v
        assert v['cqfocus'] and v['cqwar']==int(1<=v['cqphase']<=4)
        r.choose(i,'sst_close')
        assert r.m=={'ssw_plan_mode':2}
        cases+=1
        return v
    for i in range(1101,1107):
        assert get(ev[i],'is_triggered_only')=='yes'
        page(i)
    phase=[({},0),({'is_at_war':True},1),({'has_global_flag':['ai_ghost_signal']},2),
           ({'has_global_flag':['ai_invasion_ongoing','ai_ghost_signal']},3),
           ({'has_global_flag':['ai_invasion_ongoing','first_machine_world_destroyed']},4),
           ({'has_global_flag':['ai_invasion_defeated','ai_invasion_ongoing'],'is_at_war':True,'flow_energy':-2},5)]
    for kw,n in phase:
        v=page(1106,**kw)
        assert v['cqphase']==n
        if n==5:assert v['cqfocus']==1
    for kw,focus in [
        (dict(stock_energy=59,flow_energy=-10),2),
        (dict(stock_energy=60,flow_energy=-10),9),
        (dict(flow_food=-1),3),(dict(flow_minerals=-1),4),(dict(flow_alloys=-2),5),
        (dict(used_naval_capacity_integer=50),6),(dict(used_naval_capacity_integer=51),6),
        (dict(flow_alloys=0),7),({**bio,'flow_food':0},8),
        (dict(max_naval_capacity=0),9),(bio,10),
        (dict(has_technology=['tech_cruisers'],is_at_war=True),11),
        (dict(has_technology=['tech_cruisers']),12)]:
        assert page(1101,**kw)['cqfocus']==focus,kw
    def route(i,want,known='',eligible='',**kw):
        v=page(i,has_technology=['tech_'+s for s in known.split()],
               can_research_technology=['tech_'+s for s in eligible.split()],**kw)
        topics=cq14_topics(cq14_areas[i-1102])
        best=int(v['cqbest'])
        assert (topics[best-1][0] if best else None)==('tech_'+want if want else None),(want,best,v)
        assert 0<=best<=len(topics)
        return v
    for i,area in enumerate(cq14_areas,1102):
        ids=[t[0] for t in cq14_topics(area)]
        assert len(set(ids))==len(ids)
        assert page(i,has_technology=ids,can_research_technology=ids)['cqcount']==0
        assert page(i,is_researching_technology=ids,can_research_technology=ids)['cqcount']==0
    s='basic_science_lab_1 shields_1'
    d=route(1102,'administrative_ai',s,'shields_2 administrative_ai',flow_physics_research=301)
    assert (d['cqcost'],d['cqmonths'],d['cqcount'])==(1000,4,2)
    assert route(1102,'shields_2',s,'shields_2 administrative_ai',is_at_war=True)['cqmonths']==0
    route(1102,'shields_2',s,'shields_2 administrative_ai',is_researching_technology=['tech_administrative_ai'])
    route(1102,'power_plant_2','power_plant_1 shields_1','shields_2 power_plant_2',flow_energy=-1,is_at_war=True)
    route(1102,None,'disruptors_3','arc_emitter_1')
    route(1102,None,'battleships','arc_emitter_1')
    route(1102,'arc_emitter_1','battleships disruptors_3','arc_emitter_1')
    route(1102,'arc_emitter_1','stingers disruptors_3','arc_emitter_1',**bio)
    route(1102,'combat_computers_1','administrative_ai','combat_computers_1 self_aware_logic',
          has_global_flag=['ghost_signal_5_flag'])
    route(1103,None,'basic_industry','alloys_1')
    route(1103,'alloys_1','basic_industry','alloys_1',has_country_flag=['has_market_access'])
    route(1103,'alloys_1','basic_industry mine_volatile_motes','alloys_1')
    route(1103,None,'','swarmer_missiles_1')
    route(1103,'swarmer_missiles_1','harbingers','swarmer_missiles_1',**bio)
    route(1103,'cruisers','destroyers missiles_2','cruisers swarmer_missiles_1')
    route(1103,'swarmer_missiles_1','destroyers missiles_2','cruisers swarmer_missiles_1',has_global_flag=['ai_invasion_ongoing'])
    route(1103,'arkship_construction','destroyers starbase_2','starbase_3 arkship_construction',is_nomadic=True)
    route(1103,None,'destroyers','cruisers',**bio)
    route(1103,None,'destroyers','cruisers',uses_standard_ship_sizes=False)
    route(1104,None,'weavers','harbingers strike_craft_1')
    route(1104,'harbingers','weavers','harbingers strike_craft_1',**bio)
    route(1104,'strike_craft_1','weavers harbingers','harbingers strike_craft_1',**bio)
    route(1104,None,'weavers','harbingers strike_craft_1',**bio,is_beastmasters_empire=True)
    route(1104,'doctrine_navy_size_1','weavers','harbingers doctrine_navy_size_1',**bio,used_naval_capacity_integer=51)
    route(1104,'eco_simulation','weavers industrial_farming','harbingers eco_simulation',**bio,flow_food=-1)
    for n,known,opts in [(0,'',dict(uses_standard_ship_sizes=False)),
            (1,'harbingers swarmer_missiles_1 strike_craft_1',bio),(2,'harbingers',bio),(3,'',bio),
            (4,'battleships arc_emitter_1',{}),(5,'cruisers swarmer_missiles_1',{}),
            (6,'cruisers disruptors_1 disruptors_2',dict(stock_rare_crystals=3.75)),
            (7,'cruisers disruptors_1 disruptors_2',dict(stock_rare_crystals=3.74)),(8,'cruisers',{}),(9,'',{})]:
        assert page(1105,has_technology=['tech_'+k for k in known.split()],**opts)['cqfit']==n
    for funds,crystals,amount,short in [(1508,30,0,0),(3018,7.49,2,1),(3018,7.5,2,2)]:
        v=page(1105,stock_alloys=funds,stock_rare_crystals=crystals,flow_alloys=10000)
        assert (v['cqprice'],v['cqclose'])==(amount,short)
    for k in ('phase','kite','b0','biop'):
        plan=plans[k]
        r=Run(has_technology=plan.req,**{**base,**(bio if plan.bio else {})})
        r.page(1105)
        r.choose(1105,'sst_view_'+k)
        assert not r.m
        cases+=1
    for dest in range(1102,1107):
        r=Run(**base)
        r.page(1101)
        r.choose(1101,'sst_nav_'+str(dest))
        r.page(dest)
        r.choose(dest,'sst_nav_1101')
        assert not r.m
        cases+=1
    return cases

if __name__=='__main__':
    print('Contingency scenarios',verify_crisis14())
