"""Independent mask-by-mask ledger for the shared v0.12 fleet evaluator."""
def verify_fleet12():
    from modsim import Run,parse
    from modbuild import (block,fleet11_calc,fleet12_calc,fleet12_apply,
                          fleet11_rows,fleet11_groups,fleet11_profiles,fleet11_req)
    from battle import frame
    from math import ceil,isclose
    from random import Random
    old=parse(block(fleet11_calc()))
    current=parse(block(fleet12_calc()))
    masks=(2,3,6,7)
    assign={m:parse(block(fleet12_apply(m))) for m in masks}
    techs={k for req in fleet11_req.values() for k in req}
    cases=0
    def scenario(mode=1,bio=False,tech=None,stock=None,**changes):
        nonlocal cases
        cases+=1
        known=techs if tech is None else set(tech)
        cash=dict(alloys=10660,food=5000,rare_crystals=30,unity=6000,trade=2000)
        cash.update(stock or {})
        r=Run(uses_standard_ship_sizes=not bio,country_uses_bio_ships=bio,has_first_contact_dlc=True,
              has_biogenesis_dlc=True,has_technology=list(known),
              **{'stock_'+k:v for k,v in cash.items()})
        vals=dict(jwar=0,jexposed=0,jburstdays=90,jearlya=15000,jearlyf=8000,jearlyc=20,
                  plan_months=240,plan_gap=0,origin=9,pissues=0,warx=0,short=0,
                  effective=900,ward=0,factor=1,plan_price_alloys=4,plan_price_food=1,
                  plan_price_rare_crystals=10,end_alloys=20000,end_food=10000,end_rare_crystals=50,
                  end_unity=12000,end_trade=5000,mgbest=2,mgvalue=75000,mgalloys=10000,
                  mgfood=0,mgunity=5000,mgreserve=12,pickset=1,paid=1000,bill=25,overhead=10,jbudget=10)
        vals.update(changes)
        r.m={'sst_'+k:v for k,v in vals.items()}|{'ssw_flmode':mode}
        r.execute(old)
        before=dict(r.m)
        r.execute(current)
        assert all(r.m[k]==v for k,v in before.items())
        x={k[4:]:v for k,v in r.m.items() if k.startswith('sst_')}
        # Enumerate the full Cartesian product independently, charging each action only once.
        war=bool(vals['jwar'])
        duration=12 if war else vals['plan_months']
        free=vals['effective']-vals['ward']
        for mask in masks:
            mega=bool(mask&4)
            law=bool(mask&1)
            gate=(bool(vals['origin']) and free>0 and vals['factor']>0 and
                  not (vals['warx'] or vals['short'] or vals['pissues']) and
                  not (war and (vals['jexposed'] or vals['jburstdays']<0)))
            if mega:gate=gate and vals['mgbest']>0 and vals['mgvalue']>0
            if law:
                gate=(gate and vals['pickset']>0 and vals['overhead']<=vals['jbudget'] and
                      vals['end_trade']>=vals['overhead']*vals['plan_months'])
            start=vals['mgunity']*mega+vals['paid']*law
            gate=gate and cash['unity']>=start and vals['end_unity']>=start+vals['bill']*vals['plan_months']*law
            ranked=[]
            if gate:
                for row in fleet11_rows:
                    i,organic,n,a,f,c,d,_,_,_,_,low,avg,la,lf=row
                    if bool(organic)!=bio or not known.issuperset(fleet11_req[i]):continue
                    if min(mode,3)!=(1 if i<=11 else 2 if i<=17 else 3):continue
                    longest=max(frame(k).build for k in fleet11_groups[i])
                    if d>duration*free/3 or longest>duration*30*vals['factor']:continue
                    paid=(a+mega*vals['mgalloys'],f+mega*vals['mgfood'],c)
                    if paid[0]+mega*vals['mgreserve']>cash['alloys']:continue
                    if any(num>min(cash[k],vals['end_'+k]) for num,k in zip(paid,('alloys','food','rare_crystals'))):continue
                    if war and any(num>vals['jearly'+k] for num,k in zip(paid,'afc')):continue
                    cost=a*vals['plan_price_alloys']+f*vals['plan_price_food']+c*vals['plan_price_rare_crystals']
                    if i<=17:
                        score=round(low*33+avg,4)
                        loss=la*vals['plan_price_alloys']+lf*vals['plan_price_food']
                    else:
                        score=1000*fleet11_profiles[i][mode-3]/cost
                        loss=0
                    eta=max(ceil(d*3/free),ceil(longest/vals['factor']/30))
                    ranked.append((-score,loss,cost,i,a,f,c,d,n,eta))
            p='f12_'+str(mask)+'_'
            assert x[p+'count']==len(ranked),(cases,mask,x[p+'count'],ranked)
            if ranked and min(ranked)[0]<0:
                score,loss,cost,i,a,f,c,d,n,eta=min(ranked)
                expected=(i,a,f,c,d,n,cost,-score,loss,eta)
            else:expected=(0,)*10
            keys=('best','alloys','food','crystals','days','ships','price','score','lossbest','eta')
            assert all(isclose(x[p+k],val,abs_tol=1e-7) for k,val in zip(keys,expected)),(cases,mask,expected)
            r.execute(assign[mask])
            assert all(r.m['sst_fl'+k]==x[p+k] for k in keys+('count','poolalloys','poolfood','poolcrystals'))
        return x
    x=scenario()
    # The 660-alloy direct-fire wing is not jointly affordable. The 648-alloy
    # PD wing fits with the 10,000 alloy project and 12-alloy cash reserve.
    assert x['flbest']==x['f12_2_best']==x['f12_3_best']==5
    assert x['f12_6_best']==x['f12_7_best']==6
    assert x['f12_7_alloys']==648 and x['f12_7_score']<x['flscore']
    assert scenario(stock={'unity':5999})['f12_7_best']==0
    assert scenario(end_unity=11999)['f12_7_best']==0
    assert scenario(end_trade=2399)['f12_7_best']==0
    assert scenario(end_trade=2400)['f12_7_best']==6
    for opts in (dict(pickset=0),dict(jbudget=9),dict(paid=1001),dict(bill=26)):
        x=scenario(**opts)
        assert x['f12_6_best']==6 and not x['f12_7_best']
    for opts in (dict(mgvalue=0),dict(mgbest=0),dict(mgreserve=45),dict(end_alloys=10615)):
        x=scenario(**opts)
        assert x['f12_3_best']==5 and not x['f12_7_best']
    x=scenario(jwar=1,jearlya=10625)
    assert x['f12_7_best']==2 and x['f12_7_alloys']==625
    assert scenario(jwar=1,jearlya=10615)['f12_7_best']==0
    assert scenario(jwar=0,jearlya=0)['f12_7_best']==6
    for opts in (dict(jwar=1,jexposed=1),dict(jwar=1,jburstdays=-1),dict(origin=0),
                 dict(short=1),dict(warx=1),dict(pissues=1),dict(effective=0),dict(factor=0)):
        assert not scenario(**opts)['f12_2_best']
    x=scenario(1,True,mgfood=3950)
    assert x['f12_7_food']==1050 and x['f12_7_count']==1
    assert scenario(1,True,mgfood=3951)['f12_7_best']==0
    assert scenario(1,tech=fleet11_req[1])['f12_6_best']==0
    assert scenario(1,tech=fleet11_req[6])['f12_6_best']==6
    assert scenario(3,jwar=1,jearlyc=0)['f12_2_count']<scenario(3,jwar=1)['f12_2_count']
    rng=Random(120611)
    for mode in range(1,6):
        for bio in (False,True):
            for _ in range(12):
                known=techs if rng.randrange(2) else {k for k in sorted(techs) if rng.randrange(10)}
                scenario(mode,bio,tech=known,jwar=rng.randrange(2),factor=rng.choice((.5,1,2)),
                    mgalloys=rng.choice((10000,5000)),mgfood=rng.choice((0,3800,4200)),
                    end_alloys=rng.choice((610,1080,10650,20000)),jearlya=rng.choice((615,1080,12000)),
                    jearlyf=rng.choice((980,2000,5000)),jearlyc=rng.choice((0,4,12,20)),
                    plan_price_alloys=rng.choice((1,2,4,5)),plan_price_food=rng.choice((1,3)),
                    effective=rng.choice((90,140,450)),ward=rng.choice((0,45,60)))
    for m,page in zip(masks,range(811,815)):
        r=Run(uses_standard_ship_sizes=True,has_technology=list(techs),stock_alloys=20000,
              every_owned_starbase=[dict(modules={'shipyard':6})])
        r.m['ssw_flmode']=1
        data=r.page(page)
        assert data['f12_2_best']==5
        r.choose(page,'sst_advanced_home')
        assert r.m=={'ssw_flmode':1}
    return cases

if __name__=='__main__':print('Fleet budget cases passed',verify_fleet12())
