"""Direct exercise of generated ship selection and its budget constraints."""
def verify_fleet11():
    from modsim import Run,parse
    from modbuild import (fleet11_calc,fleet11_rows,fleet11_groups,fleet11_profiles,
                          fleet11_req,block,plans,simdata,trials)
    from battle import frame
    from math import isclose
    assert [r[0] for r in fleet11_rows]==list(range(1,33))
    for row in fleet11_rows:
        i,bio,n,a,f,c,d,ntech,s,b,h,minimum,avg,la,lf=row
        group=fleet11_groups[i]
        assert len(group)==n and 'pd' not in group
        assert sorted(set(t for k in group for t in plans[k].req))==fleet11_req[i]
        assert ntech==len(fleet11_req[i]) and bool(bio)==plans[group[0]].bio
        for r,p in [('alloys',a),('food',f),('rare_crystals',c)]:
            assert isclose(sum(plans[k].cost.get(r,0) for k in group),p)
        assert d==sum(frame(k).build for k in group)
        assert s>=0 and b>=0 and h>0 and min(fleet11_profiles[i])>0
        if i>17:
            assert [minimum,avg,la,lf]==[-1]*4
            continue
        ns=('incoming','point','direct') if i<12 else ('ambush','range','hard')
        key=next(k for k,v in trials[ns[0]][0].items() if v==group)
        recs=[simdata[x][key] for x in ns]
        recs+=[x['slow'] for x in recs]
        assert min(x['win'] for x in recs)==minimum
        assert abs(sum(x['win'] for x in recs)/6-avg)<.0001
        assert max(x['food'] for x in recs)==lf and max(x['alloys'] for x in recs)==la
    parsed=parse(block(fleet11_calc()))
    count=0
    techset=set(t for req in fleet11_req.values() for t in req)
    def evaluate(mode=1,bio=False,inventory=10000,settings=None,**overrides):
        nonlocal count
        count+=1
        args=dict(uses_standard_ship_sizes=not bio,country_uses_bio_ships=bio,has_first_contact_dlc=True,
            has_biogenesis_dlc=True,stock_alloys=inventory,stock_food=inventory,stock_rare_crystals=inventory,
            has_technology=techset)
        args.update(overrides)
        r=Run(**args)
        vals=dict(jwar=1,plan_months=60,plan_gap=0,pissues=0,warx=0,short=0,effective=900,ward=0,factor=1,
            plan_price_alloys=4,plan_price_food=1,plan_price_rare_crystals=10,
            end_alloys=inventory,end_food=inventory,end_rare_crystals=inventory)
        vals.update(settings or {})
        r.m={'sst_'+k:v for k,v in vals.items()}
        if mode is not None:r.m['ssw_flmode']=mode
        r.execute(parsed)
        assert all(r.m['sst_'+k]==v for k,v in vals.items())
        return {k[4:]:v for k,v in r.m.items() if k.startswith('sst_fl')}
    def skip(x):
        assert all(x[k]==0 for k in ('flships','flbest','flalloys','flfood','flcrystals','fldays','flscore')),x
    for mode in range(1,6):
        for bio in (False,True):
            for cap in (0,76,110,200,500,660,1100,4000):
                observed=evaluate(mode,bio,cap)
                candidates=[]
                for row in fleet11_rows:
                    i,organic,n,a,f,c,d,nt,ds,da,dh,minimum,avg,loss,foodloss=row
                    if organic!=bio or max(a,f,c)>cap or d>3600:continue
                    if max(frame(k).build for k in fleet11_groups[i])>360:continue
                    if (1 if i<=11 else 2 if i<=17 else 3)!=min(mode,3):continue
                    val=a*4+f+c*10
                    if i<18:
                        score=minimum*33+avg
                        lossval=loss*4+foodloss
                    else:
                        score=1000*fleet11_profiles[i][mode-3]/val
                        lossval=0
                    candidates.append((-score,lossval,val,i))
                assert observed['flcount']==len(candidates),(mode,bio,cap,observed,candidates)
                if not candidates or min(candidates)[0]>=0:
                    skip(observed)
                    continue
                win=min(candidates)[-1]
                assert observed['flbest']==win,(mode,bio,cap,observed,candidates)
                assert tuple(observed[k] for k in ('flships','flalloys','flfood','flcrystals','fldays'))==tuple(fleet11_rows[win-1][2:7])
    x=evaluate(1,has_technology=fleet11_req[1])
    # Swarm and artillery corvettes require identical tech. Backoff trials favor artillery.
    assert fleet11_req[1]==fleet11_req[4] and x['flbest']==4 and x['flcount']==2 and x['fltech']==0
    x=evaluate(1,has_technology=fleet11_req[1][:-1])
    skip(x)
    assert x['fltech']==1
    for args in [dict(settings={'end_alloys':0}),dict(stock_alloys=0),dict(settings={'pissues':1}),
                 dict(settings={'warx':1}),dict(settings={'short':10}),dict(settings={'ward':899}),
                 dict(settings={'factor':0,'effective':0}),dict(uses_standard_ship_sizes=False)]:
        skip(evaluate(1,**args))
    x=evaluate(1,has_technology=fleet11_req[1],settings={'end_alloys':659})
    assert x['fladdalloys']==1
    skip(x)
    x=evaluate(1,has_technology=fleet11_req[1],settings={'ward':810})
    assert x['flroom']==360 and x['flbest']==4 and x['fleta']==12
    x=evaluate(1,has_technology=fleet11_req[1],settings={'ward':811})
    skip(x)
    assert x['flshort']==4
    skip(evaluate(1,True,is_beastmasters_empire=True))
    skip(evaluate(1,True,has_biogenesis_dlc=False))
    skip(evaluate(1,True,stock_food=100))
    skip(evaluate(1,True,settings={'end_food':1049}))
    assert evaluate(1,True,settings={'end_food':1050})['flfood']==1050
    a=evaluate(3,settings={'jwar':0})['flcount']
    assert a-evaluate(3,settings={'jwar':0,'end_rare_crystals':0})['flcount']==3
    assert a-evaluate(3,settings={'jwar':0},has_policy_flag=['ai_outlawed'])['flcount']==1
    assert a-evaluate(3,settings={'jwar':0},has_global_flag=['ghost_signal_3_flag'])['flcount']==1
    assert a-evaluate(3,settings={'jwar':0},has_first_contact_dlc=False)['flcount']==2
    ed=dict(known=True,type='extradimensional')
    sw=dict(known=True,type='swarm')
    for contacts,expected in [([],1),([ed],3),([sw],4),([ed,sw],1),([dict(known=False,type='swarm')],1)]:
        assert evaluate(None,contacts=contacts)['flmode']==expected
        assert evaluate(0,contacts=contacts)['flmode']==expected
        assert evaluate(5,contacts=contacts)['flmode']==5
    for mode in (-1,9,1.5):
        assert evaluate(mode)['flmode']==1
    r=Run(uses_standard_ship_sizes=True,has_technology=techset,stock_alloys=20000,
          every_owned_starbase=[dict(modules={'shipyard':6})])
    r.page(713)
    r.choose(713,'sst_flpick_5')
    assert r.m['ssw_flmode']==5
    out=r.page(711)
    assert out['flmode']==5
    r.choose(711,'sst_nav_712')
    assert r.page(712)['flbest']==out['flbest']
    r.choose(712,'sst_joint_home')
    return count

if __name__=='__main__':print('Fleet joint cases passed',verify_fleet11())
