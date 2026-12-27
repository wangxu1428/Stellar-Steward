"""Check generated construction plans against explicit monthly ledgers."""
def verify_build13():
    from modsim import Run,parse
    from modbuild import block,build13_calc,_bditems,tracked
    from math import isclose
    from random import Random
    assert {k:v[2:] for k,v in _bditems.items()}=={
        k:((8,300,1) if k in 'mef' else (12,400,2)) for k in 'mefapst'}
    calc=parse(block(build13_calc()))
    cases=0
    def people(n,*jobs):
        return dict(is_unemployed=True,pop_group_size=n,can_work_specific_job=list(jobs))
    def site(*pops,**kwargs):
        return dict(name='Alpha',uses_district_set=['standard'],num_unemployed=sum(x['pop_group_size'] for x in pops),
                    every_owned_pop_group=list(pops),free_districts={'any':1,'district_mining':1,'district_generator':1,'district_farming':1},
                    has_any_industrial_zone=True,has_any_research_zone=True,free_building_slots=1)|kwargs
    def run(world,d=None,**kwargs):
        nonlocal cases
        cases+=1
        state=dict(stock_minerals=5000,stock_energy=1500,stock_alloys=0,stock_food=3000,
                   has_technology=[x[1] for x in _bditems.values()],every_owned_planet=[world])|(d or {})
        r=Run(**state)
        variables={('end_'+k):1000 for k in tracked+['unity']}
        variables.update(plan_months=120,plan_price_alloys=4,plan_price_minerals=1,plan_price_energy=1,plan_price_food=1,
            end_minerals=state['stock_minerals'],end_energy=state['stock_energy'],jbalance_alloys=state['stock_alloys'],jearlyc=0,jflcrystals=0,
            jbalance_food=state['stock_food'],jwar=0,jfront=0,jearlya=0,jearlyf=0,warx=0,
            jmega=0,jflalloys=0,jflfood=0,mgalloys=0,mgfood=0,pissues=0,
            wlym=4,wlye=6,wlyf=6,wlper=1.5,py=3,pb=6,plan_slow=1)
        variables.update(kwargs)
        start={'sst_'+k:v for k,v in variables.items()}
        r.m=dict(start)
        r.execute(calc)
        assert all(r.m[k]==v for k,v in start.items())
        assert all(k in start or k.startswith('sst_bd') for k in r.m)
        x={k[4:]:v for k,v in r.m.items() if k.startswith('sst_bd')}
        assert x['bdtried']==x['bdcount']+x['bdrejected']
        assert bool(x['bdbest'])==('sst_bdsite' in r.targets)
        return x
    miners=site(people(200,'miner'))
    x=run(miners,plan_months=60)
    assert x['bdbest']==1 and x['bdvalue']==64 and x['bdmonthly']==7 and x['bdfirst']==8
    assert run(miners,d={'stock_minerals':299})['bdbest']==0
    assert run(miners,d={'stock_minerals':300})['bdbest']==1
    assert run(miners,d={'stock_energy':111})['bdbest']==0
    assert run(miners,d={'stock_energy':112})['bdbest']==1
    assert not run(miners,jwar=1,jearlyc=2,jflcrystals=3)['bdbest']
    assert run(miners,jwar=1,jearlyc=3,jflcrystals=3)['bdbest']==1
    assert not run(miners,warx=1)['bdbest']
    assert run(miners,d={'has_technology':[]})['bdbest']==0
    for flag in ('is_wilderness_empire','is_nomadic','is_fallen_empire_spiritualist'):
        assert not run(miners,d={flag:True})['bdbest']
    for exclusion in (dict(has_modifier=['resort_colony']),dict(has_carrier_flag=['arcology_project_construction']),
                      dict(has_available_jobs=['miner']),dict(has_building_construction=True),
                      dict(free_districts={'any':1}),dict(free_districts={'district_mining':1}),
                      dict(uses_district_set=['habitat']),dict(num_unemployed=99)):
        assert not run(miners|exclusion)['bdbest']
    assert run(site(people(200,'mining_drone')),d=dict(is_gestalt=True))['bdbest']==1
    assert run(site(people(200,'technician')))['bdbest']==2
    assert run(site(people(200,'farmer')))['bdbest']==6
    assert not run(site(people(200,'farmer'),has_modifier=['wooden_planet']))['bdbest']
    assert not run(site(people(200,'farmer')),d={'is_anglers_empire':True})['bdbest']
    forge=site(people(200,'foundry'))
    x=run(forge)
    assert (x['bdbest'],x['bdvalue'],x['bdfeed'],x['bdalloymonth'],x['bdalloys'],x['bdearly'])==(3,680,12,6,648,288)
    assert not run(forge|dict(free_building_slots=0))['bdbest']
    assert not run(forge|dict(has_any_industrial_zone=False))['bdbest']
    assert not run(forge,jwar=1,jearlya=-500)['bdbest']
    assert not run(forge,d={'is_catalytic_empire':True},jbalance_food=500,py=3.75,pb=9)['bdbest']
    x=run(forge,d={'is_catalytic_empire':True},py=3.75,pb=9)
    assert x['bdfeed']==18 and x['bdalloys']==810
    both=site(people(400,'miner','foundry'))
    assert run(both)['bdbest']==4
    assert run(both,plan_price_alloys=5)['bdbest']==5
    x=run(both,d=dict(stock_minerals=700))
    # At four trade per alloy the extra smith breaks exactly even. Keep the cheaper single mine.
    assert (x['bdbest'],x['bdcost'],x['bdvalue'])==(1,300,484)
    x=run(both,d=dict(stock_minerals=700),plan_price_alloys=5)
    assert (x['bdbest'],x['bdminers'],x['bdsmiths'])==(4,200,100)
    assert run(site(people(100,'miner','foundry'),people(300,'technician')))['bdtried']==4
    assert run(site(people(200,'miner'),people(200,'foundry')))['bdworkers']==400
    lab=site(people(200,'physicist','biologist','engineer'))
    x=run(lab)
    assert x['bdlabbest']==2 and x['bdlabpoints']==108*6.5 and x['bdlabinput']==3
    assert not run(lab,end_consumer_goods=150)['bdlabbest']
    assert not run(lab|dict(has_any_research_zone=False))['bdlabbest']
    assert run(lab|dict(has_building=['building_biolab_1']))['bdlabbest']==1
    rng=Random(130613)
    for _ in range(70):
        H=rng.choice((60,120,240))
        cash=rng.choice((250,300,450,700,780,980,2200,5000))
        power=rng.choice((50,150,400,2000))
        px=rng.choice((2,4,5,8))
        rate=rng.choice((-2,0,1,4))
        x=run(both,d=dict(stock_minerals=cash,stock_energy=power),end_minerals=cash+rate*H,
              plan_price_alloys=px,plan_months=H)
        best=0
        for seq in ('m','a','ma','am'):
            cost=sum(300 if k=='m' else 400 for k in seq)
            if cost>cash:continue
            for m in ((1,2) if 'm' in seq else (0,)):
                for a in ((1,2) if 'a' in seq else (0,)):
                    M,E,A=cash-cost,power,0
                    for month in range(1,H+1):
                        M+=rate
                        if m and month>(8 if seq[0]=='m' else 20):
                            M+=m*4
                            E-=1
                        if a and month>(12 if seq[0]=='a' else 20):
                            M-=a*6
                            E-=2
                            A+=a*3
                        if min(M,E)<0:break
                    else:best=max(best,M-cash-rate*H+E-power+A*px)
        assert isclose(x['bdvalue'],best,abs_tol=1e-6),(H,cash,power,px,rate,x['bdvalue'],best)
    for pid in (931,932,933):
        r=Run(uses_standard_ship_sizes=True,stock_minerals=3000,stock_energy=1000,
              has_technology=['tech_mechanized_mining'],every_owned_planet=[miners])
        result=r.page(pid)
        assert result['bdvalue']==64 and r.targets['sst_bdsite']=='Alpha'
        r.choose(pid,'sst_long_home')
    return cases

if __name__=='__main__':print('Construction cases passed',verify_build13())
