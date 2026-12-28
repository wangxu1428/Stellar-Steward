"""Native arrival events versus an independent, exhaustive small-fleet ledger."""


def verify_arrival14():
    import random, re
    from decimal import Decimal, ROUND_FLOOR
    from modbuild import (arrival14_calc, _AR14_KEYS, _AR14_WINDOWS, _HZ_PREFS,
                          block, loc, db, bracket)
    from modsim import Run, parse, ev, get, allv, flatten
    from hulls import plans

    # Validate the chosen build and upkeep constants against the installation.
    assert plans['m1'].cost == {'alloys':110} and 'tech_corvettes' in plans['m1'].req
    assert plans['bio'].cost == {'alloys':76,'food':210} and 'tech_maulers' in plans['bio'].req
    values = dict(re.findall(r'(?m)^\s*@(\w+)\s*=\s*([\d.]+)', db('scripted_variables/03_scripted_variables_ships.txt')))
    for name, value in (
        ('corvette_size_multiplier',5),('corvette_build_time',60),('corvette_upkeep_energy',1),
        ('corvette_upkeep_alloys',.5),('corvette_logistic_upkeep_trade',1),
        ('mauler_size_multiplier',4),('mauler_stage_1_build_time',75),
        ('mauler_stage_1_upkeep_alloys',.25),('mauler_stage_1_upkeep_food',1),
        ('mauler_stage_1_upkeep_logistic',.8)):
        assert float(values[name]) == value, name
    for path, key, tech, size in (('00_ship_sizes','corvette','tech_corvettes','corvette'),
                                  ('00_biogenesis','mauler_stage_1','tech_maulers','mauler')):
        hull = ' '.join(bracket(db('ship_sizes/'+path+'.txt'), key).split())
        assert 'size_multiplier = @'+size+'_size_multiplier' in hull
        assert 'base_buildtime = @'+key+'_build_time' in hull
        assert 'construction_type = starbase_shipyard' in hull
        assert 'prerequisites = { "'+tech+'" }' in hull
    assert re.search(r'\bNAVAL_CAPACITY_MAX\s*=\s*9999\b',db('defines/00_defines.txt'))
    assert tuple(_AR14_KEYS)==('minerals','energy','food','alloys','rare_crystals','trade','consumer_goods')
    assert set(_AR14_WINDOWS)=={90,150,360}
    assert 'sst_nav_1301' in loc and 'sst_nav_1302' in loc
    effect=parse(block(arrival14_calc()))
    for k,_,arg in flatten(effect):
        if k.endswith('_variable') and k!='check_variable':
            var=get(arg,'which') if isinstance(arg,list) else arg
            assert var.startswith(('sst_ar','sst_hz')),var
        assert not k.startswith(('add_','create_','set_country_flag','set_carrier_flag','start_'))
    for i in (1301,1302):
        names=[get(o,'name') for o in allv(ev[i],'option')]
        assert names[-1]=='sst_close' and 'sst_nav_1101' in names
        assert 'sst_nav_'+str(2603-i) in names

    def milli(value):
        return int((Decimal(str(value))*1000).to_integral_value(rounding=ROUND_FLOOR))

    def reference(stock, flow, bio, lanes, room, deadline, queue, travel):
        days,size=(75,4) if bio else (60,5)
        cost=(0,0,210000,76000,0,0,0) if bio else (0,0,0,110000,0,0,0)
        upkeep=(0,0,1000,250,0,800,0) if bio else (0,1000,0,500,0,1000,0)
        starts=[]
        # Allocate the latest possible monthly slot on each lane. Test every
        # number of ships in ascending order rather than using binary search.
        for m in reversed(range(deadline//30+1)):
            if 30*m < queue or 30*m+days+travel > deadline:
                continue
            if not starts or 30*(starts[-1]-m)>=days:
                starts.extend([m]*lanes)
        def pay(n,reserve):
            cash=list(stock)
            for m in range(deadline//30+1):
                n_due=sum((0 if reserve else t)==m for t in starts[:n])
                n_ready=sum(t*30+days<30*m for t in starts[:n])
                for i in range(7):
                    cash[i]+=(flow[i] if m else 0)-n_due*cost[i]-n_ready*upkeep[i]
                    if cash[i]<0:
                        return (i+1,m,-cash[i])
        upper=lower=-1
        fail=None
        for n in range(min(room//size,len(starts))+1):
            fail=pay(n,False)
            if fail:break
            upper=n
            if not pay(n,True):lower=n
        return lower,upper,fail,starts

    cases=0
    seen=set()
    def page(bio=False,deadline=150,queue=0,travel=30,room=0,slots=3,cap=100,used=25,
             mega=(),page_id=1301,**overrides):
        nonlocal cases
        cfg=dict(uses_standard_ship_sizes=not bio,country_uses_bio_ships=bio,has_biogenesis_dlc=True,
                 has_technology=plans['bio' if bio else 'm1'].req,
                 every_owned_starbase=[dict(modules={'shipyard':slots})],
                 every_owned_megastructure=[dict(is_megastructure_type='mega_shipyard_'+t) for t in mega],
                 max_naval_capacity=cap,used_naval_capacity_integer=used)
        cfg.update({'stock_'+k:5000 for k in _AR14_KEYS})
        cfg.update(overrides)
        sim=Run(**cfg)
        prefs=dict(ssw_ardead=deadline,ssw_hzqueue=queue,ssw_hztravel=travel,ssw_hzroom=room,ssw_plan_mode=1)
        sim.m=dict(prefs)
        x=sim.page(page_id)
        seen.add(x['arwhy'])
        assert all(v==sim.m[k] for k,v in prefs.items())
        if x['arwhy'] in (0,10,11) and cap<9000:
            stock=[milli(cfg['stock_'+r]) for r in _AR14_KEYS]
            net=[milli(cfg.get('flow_'+r,0)) for r in _AR14_KEYS]
            left=max(0,min(cap-used,x['hzroom'] or cap))
            lo,hi,fail,starts=reference(stock,net,bio,int(x['arslots']),left,
                                       int(x['ardead']),x['hzqueue'],x['hztravel'])
            assert x['arbytime']==len(starts)
            assert (x['arlower'],x['arupper'])==(max(0,lo),max(0,hi)), (x,lo,hi)
            assert x['arwhy']==(10 if hi<0 else 11 if hi==0 else 0)
            if hi>0:
                assert x['arfirstday']==starts[hi-1]*30
                assert x['arfirstn']==starts[:hi].count(starts[hi-1])
                assert x['arbatches']==len(set(starts[:hi]))
                assert x['arlastday']==starts[0]*30
                assert x['ardepart']==starts[0]*30+(75 if bio else 60)
                assert x['ararrive']==x['ardepart']+x['hztravel']<=x['ardead']
            if fail:
                assert (x['arbad'],x['arbmonth'],round(x['arshort']*1000))==fail, (x,fail)
            else:
                assert x['arbad']==0
        sim.choose(page_id,'sst_close')
        assert sim.m==prefs
        cases+=1
        return x

    x=page()
    assert [x[k] for k in ('arfirstday','arfirstn','arlastday','ardepart','ararrive','arupper')]==[0,3,60,120,150,6]
    assert page(queue=30)['arupper']==3
    assert page(travel=90)['arupper']==3
    assert page(room=10)['arupper']==2
    assert page(deadline=-10,travel=-1,queue=14,room=100000)['arupper']==6
    x=page(stock_alloys=0,flow_alloys=55,page_id=1302)
    assert (x['arlower'],x['arupper'],x['arbmonth'],x['arshort'])==(0,1,2,110)
    assert page(stock_alloys=330,flow_alloys=66.8)['arupper']==4
    assert page(deadline=90,stock_alloys=110,stock_energy=1,stock_trade=1)['arshort']==.5
    assert page(deadline=90,stock_alloys=110.5,stock_energy=1,stock_trade=1)['arupper']==1
    assert page(travel=0,stock_alloys=110,stock_trade=0,stock_energy=0)['arupper']==1
    assert page(deadline=90,stock_alloys=0,flow_alloys=500)['arupper']==0
    assert page(deadline=90,stock_trade=0)['arbad']==6
    x=page(bio=True,stock_food=210,stock_alloys=76,travel=0)
    assert (x['arupper'],x['arbad'],x['arbmonth'],x['arshort'])==(0,3,5,1)
    assert page(bio=True,stock_food=211,stock_alloys=76.25,travel=0)['arupper']==1
    assert page(bio=True,stock_food=209,stock_alloys=5000)['arbad']==3
    assert page(bio=True,deadline=90,travel=30)['arwhy']==8
    assert page(stock_consumer_goods=1,flow_consumer_goods=-.5,page_id=1302)['arbmonth']==3
    assert page(stock_alloys=-1)['arwhy']==10
    assert page(slots=0)['arwhy']==7
    assert page(cap=0)['arwhy']==5
    assert page(cap=-1)['arwhy']==5
    assert page(used=110)['arwhy']==6
    assert page(used=96)['arwhy']==6
    assert page(cap=10000)['arwhy']==9
    assert page(uses_standard_ship_sizes=False)['arwhy']==1
    assert page(is_beastmasters_empire=True)['arwhy']==1
    assert page(has_technology=['tech_corvettes'])['arwhy']==2
    assert page(bio=True,has_technology=['tech_maulers'])['arwhy']==3
    assert page(bio=True,has_biogenesis_dlc=False)['arwhy']==4
    for key in ('m1','bio'):
        for missing in plans[key].req:
            tech=[k for k in plans[key].req if k!=missing]
            assert page(bio=key=='bio',has_technology=tech)['arwhy']==(3 if key=='bio' else 2)
    x=page(slots=0,mega=('0','ruined','1','2','3','restored'),every_owned_starbase=[
        {'modules':{'shipyard':2,'orbital_ring_shipyard':3},'has_starbase_building':['capital_yards']}])
    assert x['armega']==55 and x['arlocal']==5 and x['arslots']==60
    x=page(slots=500,cap=9999,used=0,deadline=360,travel=0,**{'stock_'+k:900000 for k in _AR14_KEYS})
    assert x['arupper']==1999
    assert seen==set(range(12)),seen

    rng=random.Random(130114)
    for i in range(72):
        extra={'stock_'+r:rng.randint(0,800) for r in _AR14_KEYS}
        extra.update({'flow_'+r:rng.randint(-40,120)/4 for r in _AR14_KEYS})
        page(bio=i%2==0,deadline=rng.choice(_AR14_WINDOWS),queue=rng.choice(_HZ_PREFS['queue']),
             travel=rng.choice(_HZ_PREFS['travel']),room=rng.choice(_HZ_PREFS['room']),
             slots=rng.randint(1,5),used=rng.randint(0,99),page_id=1301+i%2,**extra)
    for name,choices in (('ardead',_AR14_WINDOWS),*[('hz'+k,_HZ_PREFS[k]) for k in ('queue','travel','room')]):
        for i,v in enumerate(choices):
            r=Run()
            r.m={'ssw_'+name:v,'ssw_plan_months':60}
            r.page(1301)
            r.choose(1301,'sst_ar_'+name+'_'+str(v))
            assert r.m=={'ssw_'+name:choices[(i+1)%len(choices)],'ssw_plan_months':60}
            cases+=1
    return cases
