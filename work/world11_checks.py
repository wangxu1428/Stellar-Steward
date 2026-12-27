"""Reconcile idle people, job-specific vacancies and the shared national budget."""
def verify_world11():
    from modsim import Run,parse
    from modbuild import world11_calc
    script=parse('\n'.join(world11_calc()))
    n=0
    def person(size,*jobs,idle=True):
        return dict(is_unemployed=idle,pop_group_size=size,can_work_specific_job=list(jobs))
    def planet(name,slots,groups,local=None):
        return dict(name=name,open_jobs=slots,has_available_jobs=list(slots),
              every_owned_pop_group=groups,num_unemployed=sum(p['pop_group_size'] for p in groups if p['is_unemployed']) if local is None else local,
              can_work_specific_job=list(slots))
    def sample(planets,*,d=None,**overrides):
        nonlocal n
        r=Run(every_owned_planet=planets,**(d or {}))
        base=dict(end_energy=0,end_minerals=0,end_consumer_goods=900,end_food=0,end_alloys=0,
             supply=9,pgroups=1,pleft=0,py=3,pb=6,costlab=4.5,plan_months=60,
             jwar=0,plan_mode=0,bestcase=6,plan_slow=0)
        base.update(overrides)
        r.m={'sst_'+k:v for k,v in base.items()}
        r.execute(script)
        z={k[4:]:v for k,v in r.m.items()}
        assert z['wlworkers']==sum(z['wl'+k] for k in 'efmcapst')*100
        assert z['wlworkers']<=sum(p['num_unemployed'] for p in planets)
        assert 0<=z['wlforge']<=z['pgroups'] and 0<=z['wllab']<=3
        assert z['wlforge']+z['wlneeda']==z['pgroups']
        assert z['wllab']==sum(z['wl'+k] for k in 'pst')
        assert z['wlcount']<=len(planets)
        for k,v in base.items():assert z[k]==v
        n+=1
        # The two private candidate names must resolve to the selected
        # public name, including rollback when the sorted plan loses.
        winner='sorted' if z['wlpick'] else 'fast'
        for kind in ('industry','study'):
            pub='sst_wl'+kind
            if z['wl'+kind]:
                assert r.targets[pub]==r.targets['sst_wl'+winner+kind]
            else:assert pub not in r.targets
        return z,{k:v for k,v in r.targets.items() if not k.startswith(('sst_wlfast','sst_wlsorted'))}
    alone=planet('A',{'foundry':200,'physicist':300},[person(100,'foundry','physicist')])
    b=planet('B',{'biologist':100,'engineer':100},[person(100,'biologist'),person(100,'engineer')])
    mixed=planet('C',{'foundry':900},[person(500,'foundry',idle=False),person(100,'miner')])
    empty,t=sample([mixed])
    assert (empty['wlworkers'],empty['wlshort'],empty['wlend_minerals'],t)==(0,180,360,{})
    z,t=sample([alone,b,mixed])
    assert (z['wlworkers'],z['wlcount'],z['wlforge'],z['wllab'],z['wlend_consumer_goods'])==(300,2,1,2,720)
    assert t==dict(sst_wlindustry='A',sst_wlstudy='B')
    z,t=sample([alone],plan_mode=1)
    assert (z['wlforge'],z['wllab'],z['wlshort'],z['wld_minerals'])==(0,1,180,6)
    z,t=sample([alone],plan_mode=1,jwar=1)
    assert (z['wlforge'],z['wllab'])==(1,0)
    # In 0.11 the flexible group consumed the only foundry first. Neither
    # the inflexible group nor the second, single-purpose world got a job.
    # Check against an independent exhaustive assignment of two groups to
    # one national forge and one national science opening in either layout.
    from itertools import product
    skills=[('foundry',),('physicist',),('foundry','physicist')]
    for a,b2,split,mode in product(skills,skills,[False,True],[0,1]):
        feasible=[(i,j) for i in (None,)+a for j in (None,)+b2 if i is None or i!=j]
        preferred='physicist' if mode else 'foundry'
        expected=max((sum(x is not None for x in row),int(preferred in row)) for row in feasible)
        slots={'foundry':100,'physicist':100}
        # Same physical openings on both worlds. Only qualifications differ.
        pops=[person(100,*a),person(100,*b2)]
        worlds=([planet('A',slots,pops[:1]),planet('B',slots,pops[1:])] if split
                else [planet('L',slots,pops)])
        z,t=sample(worlds,plan_mode=mode,supply=1.5)
        result=(z['wlworkers']/100,z['wllab'] if mode else z['wlforge'])
        assert result==expected,(a,b2,split,mode,result,expected)
        assert z['wlcount']==(expected[0] if split else 1)
        if a==skills[2] and b2==skills[0] and split:
            assert t==dict(sst_wlindustry='B',sst_wlstudy='A')
    # A three-way chain must retain its original classification throughout
    # the passes even after energy and mineral shortages have been filled.
    from itertools import permutations
    roles=['technician','miner','foundry']
    slots={j:100 for j in roles}
    chain=[person(100,*roles[:i]) for i in (3,2,1)]
    for seq in permutations(chain):
        for worlds in [[planet('L',slots,seq)],
                       [planet(str(i),slots,[p]) for i,p in enumerate(seq)]]:
            z,t=sample(worlds,end_energy=-360,end_minerals=-240,supply=0)
            assert (z['wlworkers'],z['wle'],z['wlm'],z['wlforge'])==(300,1,1,1)
            assert z['wlcount']==len(worlds)
            assert (z['wlend_energy'],z['wlend_minerals'])==(0,0)
    # Idle groups too small to fill a job, non-idle specialists, unused
    # roles, and partial vacancies must not inflate the world's degree.
    narrow=planet('N',{'foundry':100,'physicist':100,'miner':100,'engineer':99},
                  [person(100,'foundry','miner','engineer'),person(99,'physicist'),person(100,'physicist',idle=False)])
    z,t=sample([alone,narrow])
    assert (z['wlworkers'],z['wlforge'],z['wllab'])==(200,1,1)
    assert t==dict(sst_wlindustry='N',sst_wlstudy='A')
    assert sample([b],jwar=1,pleft=20)[0]['wllab']==0
    assert sample([b],supply=1.499)[0]['wllab']==0
    assert sample([b],end_consumer_goods=89)[0]['wllab']==0
    assert sample([b],end_consumer_goods=90)[0]['wllab']==1
    # Bit masks 1, 2, 4 are power, food, minerals. The sorted order alone
    # gets three groups here. Direct order gets four and must be retained.
    def roles_for(mask):
        return [j for i,j in enumerate(('technician','farmer','miner')) if mask & (1<<i)]
    masks=[7,1,5,3,6,1]
    worlds=[planet(name,{j:100 for j in roles_for(slots)},
                   [person(100,*roles_for(m)) for m in masks[2*i:2*i+2]])
            for i,(name,slots) in enumerate(zip('ABC',[1,7,6]))]
    z,t=sample(worlds,end_energy=-720,end_food=-360,end_minerals=-480,supply=0,pgroups=0)
    assert (z['wltrial'],z['wlpick'],z['wlworkers'],z['wle'],z['wlf'],z['wlm'])==(1,0,400,2,1,1)
    assert (z['wlindustry'],z['wlindustrye'],z['wlindustryf'],t)==(2,1,1,{'sst_wlindustry':'B'})
    assert (z['wlend_energy'],z['wlend_food'],z['wlend_minerals'])==(0,0,-240)
    # Constrained order can win too. Each headline must follow its own
    # winning planet, not the first foundry in the direct pass.
    z,t=sample([alone,planet('Spec',{'foundry':100},[person(100,'foundry')])])
    assert (z['wltrial'],z['wlpick'],z['wlworkers'])==(1,1,200)
    assert t=={'sst_wlindustry':'Spec','sst_wlstudy':'A'}
    z,t=sample([planet('Forge',{'foundry':100},[person(100,'foundry')])])
    assert z['wltrial']==0 and z['wlforge']==1
    assert sample([planet('D',{'foundry':99},[person(200,'foundry')])])[0]['wlworkers']==0
    assert sample([planet('D',{'foundry':300},[person(99,'foundry'),person(99,'foundry')])])[0]['wlworkers']==0
    assert sample([planet('D',{'foundry':100},[person(200,'fabricator')])])[0]['wlworkers']==0
    for local in [100,200,300,400]:
        z,t=sample([planet('D',{'foundry':250},[person(200,'foundry'),person(200,'foundry')],local)],pgroups=4)
        assert z['wlworkers']==min(local,200)
    raw=planet('Supplies',{'farmer':100,'miner':100,'technician':100,'foundry':100},
               [person(300,'technician','farmer','miner','foundry')])
    z,t=sample([raw],end_food=-360,end_energy=-360,end_minerals=-240)
    assert (z['wlforge'],z['wle'],z['wlf'],z['wlm'],z['wlend_energy'],z['wlend_food'])==(0,1,1,1,0,0)
    drones=planet('Drones',{'agri_drone':100,'technician_drone':100},[person(200,'agri_drone','technician_drone')])
    for cat in [True,False]:
        z,t=sample([drones],d=dict(is_gestalt=True,is_robot_empire=True,is_nomadic=True,is_catalytic_empire=cat),
                   end_food=-360,end_energy=-720,pgroups=0)
        assert z['wlend_food']==(0 if cat else -60) and z['wlend_energy']==0
    art=planet('Goods',{'artisan':500},[person(500,'artisan')])
    z,t=sample([art],pgroups=0,end_minerals=360,end_consumer_goods=-720)
    assert (z['wlc'],z['wlend_minerals'],z['wlend_consumer_goods'])==(1,0,-360)
    z,t=sample([art],d=dict(is_catalytic_empire=True),pgroups=0,end_food=540,end_consumer_goods=-450)
    assert (z['wlc'],z['wlend_food'],z['wlend_consumer_goods'])==(1,0,0)
    calc=planet('Machine',{'calculator_physicist':400},[person(400,'calculator_physicist')])
    z,t=sample([calc],d=dict(is_gestalt=True,is_machine_empire=True,is_robot_empire=True),end_energy=540,costlab=9,pgroups=0)
    assert (z['wllab'],z['wlend_energy'],z['wld_consumer_goods'])==(3,0,0)
    z,t=sample([calc],d=dict(is_gestalt=True,is_hive_empire=True),end_minerals=480,costlab=12,pgroups=0)
    assert (z['wllab'],z['wlend_minerals'])==(2,0)
    hiveart=planet('Hive',{'artisan_drone':100},[person(100,'artisan_drone')])
    for sequence in [[calc,hiveart],[hiveart,calc]]:
        z,t=sample(sequence,d=dict(is_gestalt=True,is_hive_empire=True),end_minerals=840,
                   end_consumer_goods=-600,costlab=12,pgroups=0)
        assert (z['wllab'],z['wlc'],z['wlend_minerals'],z['wlend_consumer_goods'])==(1,1,0,0)
    z,t=sample([],d=dict(is_catalytic_empire=True),pgroups=2,py=3.75,pb=9,end_alloys=50)
    assert (z['wlshort'],z['wld_minerals'],z['wld_food'])==(400,0,18)
    for worlds in [[],[alone,b,mixed]]:
        r=Run(every_owned_planet=worlds,flow_alloys=-3,flow_minerals=100,flow_consumer_goods=9)
        for page in range(731,735):
            z=r.page(page)
            assert z['wlcount']==(2 if worlds else 0)
            if worlds:assert (r.targets['sst_wlindustry'],r.targets['sst_wlstudy'])==('A','B')
            r.choose(page,'sst_joint_home' if page==731 else 'sst_nav_731')
            n+=1
    return n
