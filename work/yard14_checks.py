"""Execution of the generated Stellaris effect, checked against independent schedules."""
def verify_yard14():
    from math import ceil
    from modsim import Run,parse
    from modbuild import (yard14_calc,block,jsteps,fleet11_groups,fleet11_req,
                          fleet11_rows,YR14_REASONS)
    from battle import frame
    from hulls import plans
    script=parse(block(yard14_calc()))
    alltech=sorted(set(t for ts in fleet11_req.values() for t in ts))
    seen=set()
    count=0
    def execute(r):
        nonlocal count
        before=dict(r.m)
        r.execute(script)
        assert all(r.m[k]==v for k,v in before.items() if not k.startswith('sst_yr'))
        assert all(k.startswith('sst_yr') for k in set(r.m)-set(before))
        x={k[6:]:v for k,v in r.m.items() if k.startswith('sst_yr')}
        for p in ('1_','2_'):
            seen.add(x[p+'why'])
            assert x[p+'ok']==(x[p+'why']==0)
            if not x[p+'id']:
                assert all(x[p+k]==0 for k in ('a','f','c','n','need','over'))
                assert all(x[p+k]==-1 for k in ('start','finish','arrive'))
        count+=1
        return x
    def run(bio=False,overrides=None,**changes):
        d=dict(uses_standard_ship_sizes=not bio,country_uses_bio_ships=bio,
               has_first_contact_dlc=True,has_biogenesis_dlc=True,has_technology=alltech,
               max_naval_capacity=240,used_naval_capacity_integer=220)
        d.update(overrides or {})
        r=Run(**d)
        v=dict(origin=9,ward=0,warn=0,warx=0,yards=3,factor=1,flbest=1,jflbest=0,
               hzdeadline=12,hzroom=0,hzqueue=0,hztravel=30,plan_price_alloys=4,
               plan_price_food=1,plan_price_rare_crystals=10)
        v.update(changes)
        r.m={'sst_'+k:t for k,t in v.items()}
        return execute(r)
    def reference(jobs,k):
        # Exact partition search, not the producer's greedy construction.
        loads={(0,)*min(k,len(jobs))}
        for t in jobs:
            loads={tuple(sorted(xs[:i]+(xs[i]+t,)+xs[i+1:])) for xs in loads for i in range(len(xs))}
        return min(xs[-1] for xs in loads)
    for i,bio,n,a,f,c,*_ in fleet11_rows:
        group=fleet11_groups[i]
        for k,speed in ((1,1),(3,1.33),(6,2),(20,.8)):
            x=run(bool(bio),jflbest=i,yards=k,factor=speed,hzqueue=30)
            assert [x['1_'+q] for q in ('id','n','a','f','c')]==[i,n,a,f,c]
            need=sum(frame(key).size for key in group)
            assert x['1_need']==need and x['1_over']==max(need-20,0)
            jobs=[ceil(frame(key).build/speed) for key in group]
            finish=30+reference(jobs,k)
            assert (x['1_finish'],x['1_arrive'],x['1_start'])==(finish,finish+30,(330-finish)//30)
            assert x['1_why']==(0 if finish+30<=360 else 8),(i,k,x)
            # Default stock is zero. The cheaper vessel must still reach the future ledger.
            assert x['2_id'] and x['2_n']==1 and x['2_need']==(4 if bio else 5)
            singles=[key for key,u in plans.items() if key!='pd' and u.bio==bool(bio)]
            def cost(key):
                return sum(plans[key].cost.get(r,0)*w for r,w in [('alloys',4),('food',1),('rare_crystals',10)])
            assert x['price']==min(map(cost,singles)) and x['price']>0
    for k in range(1,9):
        for speed in (.66,1,1.67,2.2,3.05):
            x=run(jflbest=17,yards=k,factor=speed,hztravel=0)
            assert x['1_finish']==reference([ceil(60/speed)]*2+[ceil(90/speed)]*5,k)
    assert run(flbest=13,hzdeadline=6,hztravel=0)['1_start']==0  # seven hulls on three lanes
    late=run(flbest=13,hzdeadline=6,hztravel=30)
    assert (late['1_finish'],late['1_arrive'],late['1_start'],late['1_why'])==(180,210,-1,8)
    late=run(flbest=25,hzdeadline=12,hztravel=90,hzqueue=90)
    assert (late['1_finish'],late['1_arrive'],late['1_start'],late['1_why'])==(570,660,-10,8)
    assert run(hzroom=20)['1_why']==7
    assert run(hzroom=50)['1_why']==0
    x=run(overrides=dict(max_naval_capacity=0))
    assert x['roomunknown']==x['capunknown']==x['1_ok']==1 and x['1_over']==0
    assert run(overrides=dict(has_technology=[]))['1_why']==2
    assert run(flbest=17,overrides=dict(has_first_contact_dlc=False))['1_why']==2
    assert run(flbest=26,overrides=dict(has_policy_flag=['ai_outlawed']))['1_why']==2
    assert run(True,dict(is_beastmasters_empire=True),flbest=10)['2_why']==1
    assert run(True,dict(has_biogenesis_dlc=False),flbest=10)['2_why']==1
    assert run(flbest=0)['1_why']==1
    assert run(flbest=run()['2_id'])['duplicate']==1
    for cause,settings in [(4,dict(yards=0)),(5,dict(factor=0)),(6,dict(origin=3,ward=360,warn=6))]:
        x=run(**settings)
        assert x['free']==0 and x['1_arrive']==x['2_start']==-1 and x['1_why']==x['2_why']==cause
    x=run(origin=3,ward=360,warn=6,factor=1.33)
    assert (x['reservedays'],x['reserved'],x['shortdays'])==(276,4,6)
    assert abs(x['short']-.9)<1e-6
    x=run(origin=8,ward=270,warn=3,factor=1.67)
    assert (x['reservedays'],x['free'],x['unknown'])==(2*ceil(75/1.67)+ceil(120/1.67),1,1)
    x=run(origin=5,ward=330,warn=4,factor=3.67,yards=1)
    assert x['short']==0 and x['shortdays']==3 and x['free']==0 and x['unknown']==1
    x=run(origin=4,ward=45,warn=1,factor=1.5)
    assert x['reservedays']==31 and x['unknown']==1
    x=run(origin=5,warx=2)
    assert x['unknown']==1 and x['1_why']==x['2_why']==3
    x=run(origin=9,ward=330,warn=4,warx=2)
    assert (x['unknown'],x['reserved'],x['short'],x['1_ok'])==(0,0,0,1)
    # Integration includes one completed Mega Shipyard and an unbuilt site.
    r=Run(uses_standard_ship_sizes=True,has_first_contact_dlc=True,has_technology=alltech,
          max_naval_capacity=100,used_naval_capacity_integer=99,
          every_owned_starbase=[dict(modules={'shipyard':2})],
          every_owned_megastructure=[dict(is_megastructure_type='mega_shipyard_'+i) for i in ('0','3')],
          **{'modifier:starbase_shipyard_build_speed_mult':1})
    r.execute(parse(block(jsteps)))
    r.m.update(sst_hzroom=0,sst_hzqueue=0,sst_hztravel=30,sst_hzdeadline=12)
    x=execute(r)
    assert x['slots']==22 and x['2_arrive']==60 and x['2_over']==4
    r.d.update(has_technology=[])
    r.m.update(sst_flbest=0,sst_jflbest=0)
    x=execute(r)
    assert x['1_id']==x['2_id']==0
    assert seen==set(YR14_REASONS)
    return count

if __name__=='__main__':print('Shipyard schedules checked',verify_yard14())
