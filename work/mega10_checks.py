"""Exercise the generated country scripts using deterministic prices and inventories."""

def verify_mega10():
    from modbuild import block,mega10_calc,_mgnexus,_mghurdles,_mgdb,_mgres
    from modsim import Run,parse
    from math import ceil
    scripts={641:parse(block(mega10_calc())),642:parse(block(_mgnexus())),643:parse(block(_mghurdles()))}
    tech=sorted({x['tech'] for x in _mgdb.values()})
    def site(name,**extra):
        return dict(is_megastructure_type=name,**extra)
    def evaluate(*sites,page=641,months=240,gap=0,minerals=2,alloys=4,**overrides):
        setup=dict(stock_food=50000,stock_alloys=50000,stock_unity=10000,has_technology=tech)
        setup.update(overrides)
        r=Run(every_owned_megastructure=[site(s) if isinstance(s,str) else s for s in sites],**setup)
        plan=dict(months=months,mode=0,gap=gap,price_energy=1,price_minerals=minerals,price_alloys=alloys,price_food=1)
        r.m={'sst_plan_'+k:v for k,v in plan.items()}
        r.execute(scripts[page])
        assert all(k.startswith('sst_mg') or k.startswith('sst_plan_') for k in r.m)
        return {k[4:]:v for k,v in r.m.items()}
    sphere='dyson_sphere_1'
    matter='matter_decompressor_1'
    assert len(_mgdb)==21
    assert _mgdb[1]['normal']==(20000,0,5000) and _mgdb[11]['bio']==(18750,21875,5000)
    assert _mgdb[2]['old']==sphere and _mgdb[12]['old']==matter
    def skip(x):
        assert all(x['mg'+k]==0 for k in _mgres+('best','value','days'))
    for months in (60,120):
        x=evaluate(sphere,months=months)
        assert x['mgcount']==1 and x['mgtop']==-45000
        skip(x)
    x=evaluate(sphere)
    assert (x['mgbest'],x['mgvalue'],x['mgdays'],x['mgpayback'])==(2,75000,3600,165)
    assert tuple(x['mg'+k] for k in _mgres)==(0,0,10000,0,5000,0)
    for stage in range(1,5):
        x=evaluate('dyson_sphere_'+str(stage))
        assert x['mgcount']==1 and x['mgbest']==stage+1 and x['mgvalue']==75000
    for stage in range(1,4):
        x=evaluate('matter_decompressor_'+str(stage))
        assert x['mgbest']==11+stage and x['mgvalue']==120*(500*2-25)-55000
    x=evaluate(sphere,matter,'matter_decompressor_ruined')
    assert x['mgcount']==3 and x['mgbest']==15 and x['mgdays']==4800 and x['mgvalue']==80*3900-87500
    assert evaluate(sphere,matter,minerals=3)['mgbest']==12
    assert evaluate(sphere,matter,minerals=1)['mgbest']==2
    mods={'modifier:megastructure_build_speed_mult':.5,
          'modifier:megastructures_cost_mult':-.25,
          'modifier:megastructures_unity_cost_mult':-.15,
          'modifier:megastructures_upkeep_mult':-.20}
    x=evaluate(sphere,months=120,**mods)
    assert (x['mgdays'],x['mgmonths'],x['mgalloys'],x['mgunity'])==(2400,40,7500,3000)
    assert x['mgvalue']==40000-30000-3000 and x['mgpayback']==113
    x=evaluate(matter,**mods)
    assert x['mgmonthly']==980 and x['mgvalue']==160*980-9375*4-3000
    x=evaluate('think_tank_1',page=642,**mods)
    assert x['mgupkeep']==20 and x['mgpoints']==16000
    x=evaluate('orbital_arc_furnace_1',page=643,months=60,**mods)
    assert x['mgbreak32']==ceil((750*4+600)/36+16)
    x=evaluate(sphere,**{'modifier:megastructure_build_speed_mult':.25})
    assert x['mgdays']==2880 and x['mgmonths']==144
    x=evaluate(sphere,**{'modifier:megastructure_build_speed_mult':.10})
    assert x['mgdays']==3273 and x['mgmonths']==130
    for k in ('megastructure_build_speed_mult','megastructures_cost_mult','megastructures_unity_cost_mult'):
        skip(evaluate(sphere,**{'modifier:'+k:-1}))
    skip(evaluate('dyson_sphere_ruined'))
    skip(evaluate('dyson_sphere_5','dyson_swarm_3','think_tank_3','matter_decompressor_4'))
    skip(evaluate('dyson_sphere_0'))
    x=evaluate(sphere,alloys=11.5)
    assert x['mgcount']==1 and x['mgtop']==0
    skip(x)
    for key,num in [('stock_alloys',9999),('stock_unity',4999)]:
        x=evaluate(sphere,**{key:num})
        assert x['mgcount']==0 and x['mgshort']==1
        skip(x)
    x=evaluate(sphere,gap=10,stock_alloys=10059)
    assert x['mgreserve']==60 and x['mgshort']==1
    skip(x)
    assert evaluate(sphere,gap=10,stock_alloys=10060)['mgbest']==2
    x=evaluate(sphere,country_uses_bio_ships=True,stock_food=17500,stock_alloys=5000)
    assert (x['mgalloys'],x['mgfood'],x['mgunity'],x['mgvalue'])==(5000,17500,5000,77500)
    skip(evaluate(sphere,country_uses_bio_ships=True,stock_food=17499))
    for i,d in _mgdb.items():
        page=641 if i<20 else 642 if i<30 else 643
        x=evaluate(site(d['old'],is_upgrading=True),page=page)
        assert x['mgcount']==0 and x['mgbusy']==1,(i,x)
        x=evaluate(d['old'],page=page,has_technology=[])
        assert x['mgcount']==0 and x['mglocked']==1,(i,x)
        x=evaluate(d['old'],page=page,stock_alloys=0)
        assert x['mgcount']==0 and x['mgshort']==1,(i,x)
        x=evaluate(d['old'],page=page)
        assert x['mgcount']==1,(i,x)
    x=evaluate(sphere,sphere,site(sphere,is_upgrading=True))
    assert x['mgcount']==2 and x['mgbusy']==1 and x['mgvalue']==75000
    skip(evaluate(sphere,has_country_flag=['built_dyson_sphere_swarm']))
    assert evaluate(sphere,has_country_flag=['built_dyson_sphere_swarm'],has_relic=['r_contingency_core'])['mgbest']==2
    skip(evaluate(sphere,has_country_flag=['built_dyson_sphere_contingency_swarm'],has_relic=['r_contingency_core']))
    def local(**p):
        return dict(any_system_planet=[dict(sapient_pop_amount=0,owner=True)|p])
    for s in [site(sphere,system_has_arc_furnace=True),
              site(sphere,solar_system=dict(has_star_flag=['arc_furnace_construction'])),
              site(sphere,solar_system=local(is_colony=True)),
              site(sphere,solar_system=local(sapient_pop_amount=5)),
              site('dyson_sphere_4',solar_system=local(has_modifier=['consecrated_world'],is_frozen_by_dyson_sphere=True))]:
        x=evaluate(s)
        assert x['mgsite']==1 and x['mgcount']==0
        skip(x)
    primitive=site(sphere,solar_system=local(is_colony=True,is_primitive=True))
    assert evaluate(primitive)['mgsite']==1
    assert evaluate(primitive,has_policy_flag=['interference_aggressive'])['mgbest']==2
    assert evaluate(site(sphere,solar_system=local(is_colony=True,is_artificial=True)))['mgbest']==2
    x=evaluate('think_tank_0',page=642)
    assert (x['mgbest'],x['mgpoints'],x['mgresearch'],x['mgspeed'],x['mgupkeep'])==(21,12000,100,5,20)
    x=evaluate('think_tank_0','think_tank_ruined',page=642)
    assert (x['mgbest'],x['mgpoints'],x['mgresearch'],x['mgspeed'],x['mgupkeep'])==(24,24000,300,15,75)
    assert evaluate('think_tank_0',months=60,page=642)['mgbest']==0
    assert evaluate('think_tank_3',page=642)['mgcount']==0
    x=evaluate('orbital_arc_furnace_1','dyson_swarm_1','orbital_arc_furnace_destroyed',page=643,months=60)
    assert x['mgcount']==3 and x['mgbreak32']==ceil(5000/24+20) and x['mgbreak42']==ceil(6500/24+5*4)
    assert x['mgbreak35']==ceil(14000/36+100)
    x=evaluate('orbital_arc_furnace_1',site('dyson_swarm_1',is_upgrading=True),page=643)
    assert x['mgcount']==1 and x['mgbusy']==1 and x['mgbreak42']==0 and x['mgbreak32']==ceil(5000/204+20)
    for p in scripts:
        r=Run(has_technology=tech,stock_alloys=50000,stock_unity=10000,
              every_owned_megastructure=[site(sphere),site('think_tank_0'),site('dyson_swarm_1')])
        x=r.page(p)
        assert x['mgcount']==1
        r.choose(p,'sst_plan_home')
    print('Megastructure checks passed: 21 transitions, stock, bio, sites, tech, busy, reserve, timing, net, science, thresholds')

if __name__=='__main__':verify_mega10()
