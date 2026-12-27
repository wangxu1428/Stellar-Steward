"""Independent cash/eligibility cases for one interplanetary labor proposal."""
def verify_move13():
    from modsim import Run,parse
    from modbuild import move13_calc,_mvhab,_mvunit,_mvrate,_mvfloor,_mvebase,_mvubase,_mvslave,_mvwaive
    from math import isclose
    assert (_mvunit,_mvhab,_mvrate,_mvfloor,_mvebase,_mvubase,_mvslave)==(100,.2,10,.1,100,10,50)
    assert set(_mvwaive)=={'civic_corvee_system','civic_machine_ota_updates','civic_hive_subsumed_will'}
    script=parse('\n'.join(move13_calc()))
    common=dict(is_colony=True,is_controlled_by='owner',sapient_pop_amount=250)
    pop=dict(is_sapient=True,is_unemployed=True,is_pop_category='worker',pop_group_size=100,
             can_work_specific_job=['foundry'])
    source=dict(common,name='Origin',num_unemployed=100,free_jobs=0,colony_age=61,every_owned_pop_group=[pop])
    dest=dict(common,name='Destination',num_unemployed=0,free_housing=100,habitability=.2,
              can_colony_receive_auto_migration=True,has_available_jobs=['foundry'],open_jobs={'foundry':100})
    d=dict(type='default',flow_alloys=-3,flow_minerals=100,no_market=True,stock_energy=100,stock_unity=10,
           has_policy_flag=['resettlement_allowed'],every_owned_planet=[source,dest])
    base=dict(wlneeda=1,end_energy=100,jbalance_unity=10,jed=0,paid=0,jmega=0,mgunity=0,mgfood=0,
              plan_months=60,py=3,pb=6,end_minerals=354,jearlyf=261,jflfood=0,jhalf=30,jwar=0,
              jbalance_food=531,jbalance_alloys=-180,warx=0)
    n=0
    def trial(who=None,home=None,to=None,country=None,**kwargs):
        nonlocal n
        src=dict(source,every_owned_pop_group=[pop|(who or {})])|(home or {})
        r=Run(**(d|dict(every_owned_planet=[src,dest|(to or {})])|(country or {})))
        previous={'sst_'+k:v for k,v in (base|kwargs).items()}
        r.m.update(previous)
        r.execute(script)
        assert all(r.m[k]==v for k,v in previous.items())
        z={k[4:]:v for k,v in r.m.items() if k.startswith('sst_mv')}
        assert z['mvtries']<=8
        assert z['mvok'] or (z['mvgain']==z['mvfeed']==0)
        if z['mvpair']:
            assert r.targets['sst_mvfrom']!=r.targets['sst_mvto']
        if z['mvok']:
            assert z['mvmanual'] and z['mvknown'] and z['mvbalance']>=0
            assert z['mve']<=z['mvbanke'] and z['mvu']<=z['mvbanku']
        n+=1
        return z,r.targets
    z,t=trial()
    assert (z['mvstatus'],z['mve'],z['mvu'],z['mvauto'],z['mveta'],z['mvfeed'],z['mvgain'],z['mvleft'])==(3,100,10,1,10,354,177,3)
    assert t['sst_mvfrom']=='Origin' and t['sst_mvto']=='Destination'
    assert trial(wlneeda=0)[0]['mvstatus']==1
    for kwargs in [
        dict(who=dict(pop_group_size=99)),dict(who=dict(is_unemployed=False)),dict(who=dict(has_virtual_species_trait=True)),
        dict(who=dict(is_being_purged=True)),dict(who=dict(is_being_assimilated=True)),dict(who=dict(can_work_specific_job=['fabricator'])),
        dict(home=dict(sapient_pop_amount=199)),dict(home=dict(has_available_jobs=['miner'])),dict(home=dict(free_jobs=100)),
        dict(home=dict(has_modifier=['planet_culture_shock'])),dict(home=dict(has_ground_combat=True)),
        dict(to=dict(is_controlled_by='other')),dict(to=dict(is_under_colonization=True)),dict(to=dict(has_orbital_bombardment=True)),
        dict(to=dict(is_planet_class='pc_cosmogenesis_world')),dict(to=dict(open_jobs={'foundry':99})),
        dict(to=dict(num_unemployed=100)),dict(to=dict(free_housing=99)),dict(to=dict(habitability=.199))]:
        assert trial(**kwargs)[0]['mvstatus']==2,kwargs
    for kwargs in [dict(country=dict(stock_energy=99)),dict(country=dict(stock_unity=9)),dict(end_energy=99),
                   dict(jbalance_unity=9),dict(jed=1,paid=1),dict(jmega=1,mgunity=1),dict(end_minerals=353),dict(warx=1)]:
        z,_=trial(**kwargs)
        assert z['mvstatus']==4 and not z['mvok'],kwargs
    assert trial(country=dict(has_policy_flag=[]))[0]['mvstatus']==4
    assert trial(country=dict(has_policy_flag=[]),home=dict(colony_age=60))[0]['mvstatus']==6
    assert trial(who=dict(has_trait=['trait_rooted']),end_energy=99)[0]['mvstatus']==5
    assert trial(who=dict(has_trait=['trait_pathogenic_genes']))[0]['mvmanual']==0
    assert trial(who=dict(has_trait=['trait_self_modified']))[0]['mvmanual']==0
    assert trial(to=dict(can_colony_receive_auto_migration=False))[0]['mvauto']==0
    z,_=trial(who=dict(has_migration_control=True))
    assert (z['mvmanual'],z['mvok'],z['mvauto'],z['mveta'])==(1,1,0,0)
    assert trial(who=dict(has_migration_control=True),country=dict(is_synthetic_empire=True))[0]['mvauto']==1
    assert trial(who=dict(is_pop_category='unmapped'))[0]['mvknown']==0
    assert trial(who=dict(is_pop_category='civilian',is_unemployed=False))[0]['mvok']==1
    assert trial(home={'modifier:planet_resettlement_unemployed_mult':1})[0]['mveta']==5
    z,_=trial(who=dict(is_pop_category='slave_unemployment'))
    assert (z['mve'],z['mvu'])==(50,0)
    for civic in _mvwaive:
        z,_=trial(country=dict(has_valid_civic=[civic],stock_unity=0),jbalance_unity=0)
        assert z['mvok'] and z['mvu']==0
    for organic,expect in [(True,10),(False,65)]:
        z,_=trial(who={'is_organic_species':organic,'modifier:pop_resettlement_cost_mult':-.35,
                       'modifier:pop_organic_resettlement_cost_mult':-.75})
        assert isclose(z['mve'],expect) and isclose(z['mvu'],expect/10)
    z,_=trial(who=dict(is_pop_category='maintenance_drone',has_migration_control=True,can_work_specific_job=['fabricator']),
              to=dict(has_available_jobs=['fabricator'],open_jobs={'fabricator':100}),
              country=dict(is_gestalt=True,has_policy_flag=[]))
    assert z['mvok']==1 and z['mvauto']==1
    for mid,expected in [(261,1),(260,0)]:
        z,_=trial(country=dict(is_catalytic_empire=True),py=3.75,pb=9,jwar=1,jearlyf=mid)
        assert z['mvok']==expected and z['mvfeed']==531*expected
    assert trial(country=dict(is_catalytic_empire=True),pb=9,jwar=1,jflfood=1)[0]['mvok']==0
    expensive=source|dict(every_owned_pop_group=[pop|{'modifier:pop_resettlement_cost_mult':.25}])
    z,t=trial(country=dict(every_owned_planet=[expensive,source|dict(name='Low'),dest,dest|dict(name='Other')]))
    assert (z['mvtries'],z['mvgain'],t['sst_mvfrom'],t['sst_mvto'])==(2,177,'Low','Destination')
    z,t=trial(country=dict(every_owned_planet=[source|dict(name=str(i)) for i in range(10)]+[dest]))
    assert z['mvtries']==8 and z['mvgain']==177
    for i in (911,912,913):
        r=Run(**d)
        z=r.page(i)
        assert z['mvok'] and z['mvgain']==177 and z['mvleft']==3 and z['wlforge']==0
        assert r.targets['sst_mvfrom']=='Origin' and r.targets['sst_mvto']=='Destination'
        r.choose(i,'sst_long_home')
        r.d['every_owned_planet']=[]
        z=r.page(i)
        assert z['mvstatus']==2 and 'sst_mvfrom' not in r.targets
        r.choose(i,'sst_close')
        n+=2
    return n
