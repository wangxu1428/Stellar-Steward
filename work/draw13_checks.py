"""Finite weighted pool and probability checks, independent of live game data."""
def verify_draw13():
    import math,random
    from functools import lru_cache
    from modsim import Run,parse
    from modbuild import (draw13_calc,dr13_probability,draw13_rows,draw13_base,draw13_previous,
                          dr13_cap,dt12_index,tech11_rows)
    assert (draw13_base,draw13_previous)==(3,.5)
    assert len(draw13_rows)==683 and sum(t['shift'] for t in draw13_rows)==7
    assert sum(bool(t['zeros']) for t in draw13_rows)==126
    src='\n'.join(draw13_calc())
    # Two choices share one pass, with seven area-changing rows in both gated subjects.
    assert src.count('can_research_technology = ')==690
    plan=parse(src)
    numeric=parse('\n'.join(dr13_probability('drs')))
    def exact(w,rivals,k):
        @lru_cache(None)
        def miss(left,steps):
            if steps==0:return 1.
            return sum(v*miss(left[:j]+left[j+1:],steps-1) for j,v in enumerate(left))/(w+sum(left))
        return 1-miss(tuple(rivals),k)
    def approx(w,rivals,k):
        # Enumerate the position of the heaviest rival, including never drawn.
        # Independent from the generated two-state probability recurrence.
        n=len(rivals)
        if k>n:return 1.
        heavy=max(rivals)
        mean=(sum(rivals)-heavy)/(n-1) if n>1 else 0
        def lights(j):return (n-1-j)*mean
        def before(j):return math.prod(lights(m)/(w+heavy+lights(m)) for m in range(j))
        miss=before(k)
        for j in range(k):
            miss+=before(j)*heavy/(w+heavy+lights(j))*math.prod(lights(m)/(w+lights(m)) for m in range(j,k-1))
        return 1-miss
    runs=0
    def checknums(z,w,rivals,k):
        def near(x,y):
            assert math.isclose(x,y,abs_tol=1e-7,rel_tol=1e-8),(x,y,w,rivals,k)
        if not w or not k or (k>dr13_cap and len(rivals)>=k):
            assert z['valid']==0 and z['wait']==-1
            return
        assert z['valid']==1
        q=approx(w,rivals,k)
        near(z['prob'],q*100)
        near(z['prev'],approx(w*.5,rivals,k)*100)
        near(z['multi'],100*(1-(1-q)**3))
        near(z['wait'],1/q)
        if len(rivals)<=8:
            real=exact(w,rivals,k)
            assert z['lo']-1e-7<=real*100<=z['hi']+1e-7,(z,real,w,rivals,k)
        assert -1e-7<=z['lo']<=z['prob']+1e-7 and z['prob']<=z['hi']+1e-7<=100.00001
    def numbers(w,rivals,k):
        nonlocal runs
        r=Run()
        r.m.update(sst_drslots=k,sst_drsw=w,sst_drsn=1+len(rivals),sst_drssum=w+sum(rivals),
                   sst_drsmin=min([w]+rivals),sst_drsmax=max([w]+rivals),sst_drswait=-1,sst_drsvalid=0,
                   sst_drssecond=sorted([w]+rivals,reverse=True)[1] if rivals else 0)
        r.execute(numeric)
        z={k[7:]:v for k,v in r.m.items() if k.startswith('sst_drs')}
        checknums(z,w,rivals,k)
        runs+=1
        return z
    rng=random.Random(13013)
    raw=[t['weight'] for t in draw13_rows if t['weight']>0]
    for n in range(1,10):
        for k in range(n+2):
            for j in range(3):
                weights=rng.choices(raw,k=n)
                numbers(weights[0],weights[1:],k)
    for k in (1,3,6,12,13,20):numbers(100,[100]*15,k)
    assert math.isclose(numbers(90,[90]*5,3)['prob'],50,abs_tol=1e-8)
    longtail=numbers(60,[65000,1,1,1],3)
    assert longtail['hi']-longtail['lo']>75
    assert math.isclose(longtail['prob'],100*exact(60,[65000,1,1,1],3),abs_tol=1e-8)
    for w,rivals in [(65000,[10000,2,2,2]),(65000,[65000,2,2,2]),(1,[65000,10000,100,75,7.5])]:
        numbers(w,rivals,3)
    assert numbers(0,[100],1)['valid']==0
    def assess(short,deep,eligible,known=(),slots=3,**case):
        nonlocal runs
        r=Run(can_research_technology=eligible,has_technology=known,**(case|{'modifier:num_tech_alternatives_add':slots-3}))
        first=next((i for i,t in enumerate(tech11_rows,1) if t['key']==short),0)
        r.m.update(sst_rtfirst=first,sst_dtnext=dt12_index[deep]+1 if deep else 0)
        before=r.m.copy()
        r.execute(plan)
        assert all(r.m[k]==v for k,v in before.items())
        assert all(k.startswith('sst_dr') for k in r.m.keys()-before.keys())
        assert r.m['sst_drslots']==max(0,slots)
        runs+=1
        return [{k[7:]:v for k,v in r.m.items() if k.startswith('sst_dr'+p)} for p in ('s','d')]
    ai='tech_administrative_ai'
    fusion='tech_fusion_power'
    labs='tech_basic_science_lab_1'
    lab2='tech_basic_science_lab_2'
    options=[ai,'tech_disruptors_1',fusion,'tech_power_plant_2','tech_space_science_1']
    pre=[labs,'tech_lasers_2','tech_fission_power','tech_power_plant_1','tech_space_construction']
    for k in (-1,0,1,2,3,4,5,6):
        s,d=assess(ai,fusion,options,pre,k)
        assert (s['n'],d['n'],s['sum'],d['sum'])==(5,5,565,565)
        assert d['max']==190 and d['second']==100
        checknums(s,100,[75,190,100,100],max(0,k))
        checknums(d,190,[75,100,100,100],max(0,k))
    s,d=assess(ai,lab2,options+[lab2],pre)
    assert d['valid']==0 and d['zero']==1 and s['n']==5
    s,d=assess(ai,lab2,options+[lab2],pre,has_country_flag=['has_market_access'])
    assert d['valid']==1 and s['n']==6
    assert not assess(ai,None,[ai])[0]['valid']
    assert not assess(ai,None,[ai],[labs,ai])[0]['valid']
    s,d=assess(ai,labs,[labs,'tech_dyson_sphere'],['tech_mega_engineering'])
    assert (s['unknown'],s['zero'],d['unknown'],d['valid'])==(1,1,1,0)
    assert assess(None,None,options,pre)[0]['n']==0
    tied=assess(ai,None,[ai,'tech_power_plant_2','tech_disruptors_1'],pre,1)[0]
    assert tied['second']==tied['max']==100
    # Bio strike craft migrate from engineering to society, without duplicating weight.
    for bio in (False,True):
        s,d=assess('tech_stingers','tech_strike_craft_1',['tech_stingers','tech_strike_craft_1'],
                   ['tech_harbingers'],country_uses_bio_ships=bio)
        assert d['area']==(1 if bio else 2) and d['n']==(2 if bio else 1)
        assert s['valid']==int(bio) and d['valid']==1
    repeat='tech_repeatable_improved_tile_energy_output'
    assert assess(ai,None,[ai,repeat],[labs,repeat,'tech_power_plant_3'])[0]['n']==2
    for seen in (False,True):
        r=Run(has_technology=pre,can_research_technology=(options+[lab2]) if seen else [],
              has_country_flag=['has_market_access'],empire_size=100,flow_physics_research=100,
              flow_society_research=100,flow_engineering_research=100)
        r.m.update(ssw_plan_months=240,ssw_plan_mode=1)
        for i in (921,922,923,924):
            z=r.page(i)
            if i!=924:
                assert z['drsvalid']==z['drdvalid']==int(seen)
                if seen:assert z['drsn']==z['drdn']==6
            r.choose(i,'sst_close')
            assert r.m==dict(ssw_plan_months=240,ssw_plan_mode=1)
            runs+=1
    return runs
