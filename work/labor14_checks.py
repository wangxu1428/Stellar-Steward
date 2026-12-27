"""Run the actual labor program against isolated AI-free colony fixtures."""

def verify_labor14():
    from itertools import product
    from modsim import Run,parse,flatten
    from modbuild import block,labor14_calc,LA14_OPEN_LABELS,LA14_BUILD_LABELS
    assert set(LA14_OPEN_LABELS)==set('amfe') and set(LA14_BUILD_LABELS)==set(range(1,7))
    script=parse(block(labor14_calc()))
    assert not any(k.startswith(('add_','remove_','resettle_','set_country_flag','set_carrier_flag')) for k,_,_ in flatten(script))
    tech=['tech_mechanized_mining','tech_power_plant_1','tech_industrial_farming','tech_basic_industry']
    room=dict(any=1,district_mining=1,district_generator=1,district_farming=1)
    cases=0
    def pop(*jobs,n=100,**flags):
        return dict(pop_group_size=n,is_unemployed=True,can_work_specific_job=list(jobs))|flags
    def world(name,*people,slots=None,**flags):
        return dict(name=name,is_colony=True,is_controlled_by='owner',uses_district_set=['standard'],
                    free_districts=room,free_building_slots=1,has_any_foundry_zone=True,
                    num_unemployed=sum(p['pop_group_size'] for p in people),every_owned_pop_group=list(people),
                    open_jobs=slots or {},has_available_jobs=list(slots or {}))|flags
    def run(*worlds,**flags):
        nonlocal cases
        cases+=1
        r=Run(**(dict(has_technology=tech,every_owned_planet=list(worlds))|flags))
        before={'sst_wlworkers':999,'sst_pgroups':0,'sst_jbalance_alloys':-999,'sst_wlneeda':0}
        r.m=dict(before)
        r.execute(script)
        assert all(r.m[k]==v for k,v in before.items())
        assert all(k in before or k.startswith('sst_la') for k in r.m)
        d={k[6:]:v for k,v in r.m.items() if k.startswith('sst_la')}
        targets={k[6:]:v for k,v in r.targets.items()}
        for i in range(1,7):
            p=str(i)+'_'
            ok,n1,n2,c1,c2,m1,m2,u1,u2=(d[p+k] for k in ('ok','n1','n2','c1','c2','m1','m2','u1','u2'))
            assert bool(ok)==(p+'site' in targets)
            if not ok:
                assert (n1,n2,c1,c2,m1,m2,u1,u2)==(0,)*8
                continue
            assert n1 in (1,2)
            assert (c1,m1,u1)==((400,12,2) if i in (4,6) else (300,8,1))
            if i<5:assert (n2,c2,m2,u2)==(0,)*4
            else:
                assert n2 in (1,2)
                assert (c2,m2,u2)==((400,20,2) if i==5 else (300,20,1))
        for k in 'amfe':
            assert bool(d['open'+k])==('open'+k+'_site' in targets)
        return d,targets
    def builds(d):
        return tuple(d[str(i)+'_n1'] for i in range(1,7))
    def opens(d):
        return tuple(d['open'+k] for k in 'amfe')
    alljobs=('miner','technician','farmer','foundry')
    allroles=pop(*alljobs,n=400)
    idle=world('Idle',allroles)
    d,t=run(idle)
    assert builds(d)==(2,2,2,2,2,2) and d['5_n2']==d['6_n2']==2
    assert opens(d)==(0,)*4 and set(t.values())=={'Idle'}
    # A single team with an existing vacancy cannot also justify a new
    # foundry. An unrest timer overrides ordinary construction even after
    # stability recovered, while filling a local job is still considered.
    one=world('One',pop('foundry'),slots={'foundry':100})
    d,_=run(one)
    assert opens(d)==(1,0,0,0) and builds(d)==(0,)*6
    for risk in [dict(planet_stability=24,pop_amount=1000),
                 dict(planet_stability=34,has_modifier=['instability_join_revolt']),
                 dict(planet_stability=45,has_carrier_flag=['unrest_timer']),
                 dict(free_amenities=-1)]:
        assert builds(run(idle|risk)[0])==(0,)*6
        assert opens(run(one|risk)[0])==(1,0,0,0)
    assert builds(run(idle|dict(planet_stability=25,pop_amount=1000))[0])==(2,2,2,2,2,2)
    assert builds(run(idle|dict(planet_stability=35,has_modifier=['instability_join_revolt']))[0])==(2,2,2,2,2,2)
    # Independent exhaustive reference: assign each of three people (teams)
    # to at most one job or leave it idle. An extra 100 on the colony counter
    # cannot qualify for a role the underlying pop groups cannot work.
    for masks in product(range(4),repeat=3):
        choices=[[0]+[j for j in (1,2) if mask&j] for mask in masks]
        people=[pop(*[name for j,name in [(1,'miner'),(2,'foundry')] if mask&j]) for mask in masks]
        for cap in (1,2,3,4):
            feasible=[(a.count(1),a.count(2)) for a in product(*choices)
                      if 3-a.count(0)<=cap and max(a.count(1),a.count(2))<=2]
            expected=max([(m+a,a,m) for m,a in feasible if m*a] or [(0,0,0)])
            _,a,m=expected
            d,_=run(world('M',*people,num_unemployed=cap*100))
            assert (d['1_n1'],d['4_n1'])==tuple(max(x) for x in zip(*feasible))
            assert (d['5_n1'],d['5_n2'],d['6_n1'],d['6_n2'])==(m,a,a,m),(masks,cap,d)
    # Each role is an alternative, limited per world rather than by the
    # empire-wide minimum of open jobs and available people.
    none=world('No fit',pop('miner',n=600),slots={'foundry':600})
    partial=world('Partial',pop(*alljobs),slots={'foundry':99})
    first=world('First',pop(*alljobs,n=199),slots={j:750 for j in alljobs})
    more=world('More',pop(*alljobs,n=450),slots={'foundry':255,'miner':199},has_building_construction=True)
    d,t=run(none,partial,first,more,idle)
    assert opens(d)==(3,2,1,1) and d['busy']==0
    assert all(t['open'+k+'_site']=='First' for k in 'amfe')
    assert all(t[str(i)+'_site']=='Idle' for i in range(1,7))
    for other in ['artisan','physicist','biologist','engineer','fabricator']:
        d,_=run(world('Excluded',allroles,slots={other:100}))
        assert not any(opens(d)+builds(d))
    bad=[dict(is_unemployed=False),dict(is_being_assimilated=True),dict(is_being_purged=True),
         dict(has_virtual_species_trait=True),dict(is_on_slave_market=True),
         dict(is_pop_category='civilian'),dict(is_pop_category='maintenance_drone')]
    unavailable=[pop(*alljobs,**flag) for flag in bad]+[pop(*alljobs,n=99)]*2
    d,_=run(world('No hires',*unavailable),world('No workers',*unavailable,slots={'foundry':200}))
    assert not any(opens(d)+builds(d))
    for flag in [dict(has_country_flag=['virtual_jobs']),dict(is_wilderness_empire=True)]:
        d,_=run(first,idle,**flag)
        assert not any(opens(d)+builds(d))
    for flag in [dict(has_carrier_flag=['virtual_jobs']),dict(is_controlled_by='enemy'),dict(is_colony=False),
                 dict(has_ground_combat=True),dict(has_orbital_bombardment=True),dict(is_under_colonization=True)]:
        d,_=run(first|flag,idle|flag)
        assert not any(opens(d)+builds(d))
    drone=pop('fabricator','mining_drone','technician_drone','agri_drone',n=200)
    d,t=run(world('D',drone,slots={j:100 for j in drone['can_work_specific_job']}),
            world('B',drone),idle,is_gestalt=True,is_machine_empire=True)
    assert opens(d)==(1,1,1,1) and builds(d)==(2,2,2,2,1,1) and t['5_site']=='B'
    for flag in [dict(has_technology=[]),dict(is_nomadic=True),dict(is_fallen_empire_spiritualist=True)]:
        d,_=run(idle,**flag)
        assert not any(builds(d))
    for flag in [dict(uses_district_set=['ring_world']),dict(has_modifier=['resort_colony']),
                 dict(has_carrier_flag=['arcology_project_construction'])]:
        d,_=run(idle|flag)
        assert not any(builds(d))
    d,_=run(idle|dict(has_building_construction=True),first,world('Busy',allroles,has_building_construction=True))
    assert not any(builds(d)) and d['busy']==2 and opens(d)==(1,1,1,1)
    for flag in [dict(has_any_foundry_zone=False,has_any_industrial_zone=True),dict(free_building_slots=0),
                 dict(has_modifier=['slave_colony'])]:
        d,_=run(idle|flag)
        assert builds(d)==(2,2,2,0,0,0)
    d,_=run(idle|dict(free_districts=room|dict(any=0),has_any_foundry_zone=False,has_mixed_industrial_zone=True))
    assert builds(d)==(0,0,0,2,0,0)
    d,_=run(idle|dict(free_districts=room|dict(district_mining=0)))
    assert builds(d)==(0,2,2,2,0,0)
    d,_=run(idle|dict(has_modifier=['wooden_planet']))
    assert builds(d)==(2,2,0,2,2,2)
    d,_=run(idle,is_anglers_empire=True)
    assert builds(d)==(2,2,0,2,2,2)
    d,t=run(world('Mine',pop('miner',n=200),pop('foundry')),
            world('Forge',pop('miner'),pop('foundry',n=200)))
    assert t['1_site']=='Mine' and t['4_site']==t['5_site']==t['6_site']=='Forge'
    assert (d['5_n1'],d['5_n2'])==(1,2)
    return cases
