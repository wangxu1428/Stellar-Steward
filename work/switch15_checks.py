"""Exercise country permissions against the generated native selectors."""

def verify_switch15():
    from modsim import Run,auto,exc,ev,allv,get,keys,flatten
    from modbuild import _switch15_jobs,_switch15_designs

    cases=0
    def click(sim,page,key,on):
        nonlocal cases
        sim.page(page)
        buttons=[get(b,'name') for b in allv(ev[page],'option')
                 if sim.test(get(b,'trigger',[]))]
        before=('sst_on_' if on else 'sst_off_')+key
        hidden=('sst_off_' if on else 'sst_on_')+key
        assert before in buttons and hidden not in buttons,(page,key,buttons)
        sim.choose(page,before)
        cases+=1

    def select(k,**data):
        if k in ('penal','slave','resort','wilderness'):
            return Run(has_designation=['col_'+('wilderness_capital' if k=='wilderness' else k)],**data)
        if k=='farming_habitat':
            return Run(has_farming_designation=True,uses_district_set=['habitat'],**data)
        if k=='generator_betharian':
            return Run(has_generator_designation=True,has_deposit=['d_betharian_deposit'],
                       has_technology=['tech_mine_betharian'],**data)
        label='capital_urban' if k=='capital' else k
        return Run(**{'has_'+label+'_designation':True},**data)

    for page in range(1501,1506):
        for k,_,v in flatten(ev[page]):
            assert k not in ('set_carrier_flag','remove_carrier_flag','change_variable','set_country_flag')
            if k=='set_variable':
                assert get(v,'which').startswith('ssw_') and get(v,'value')=='1'
        cases+=1
    for i,(k,_,_) in enumerate(_switch15_designs):
        key='ssw_skip15_'+k
        page=1503+i//6
        test=select(k)
        original=test.plans()
        assert len(original)==1,(k,original)
        click(test,page,key,False)
        assert not test.plans(),(k,test.plans())
        for native in (dict(is_ai=True),dict(has_carrier_flag=['sst_bypass@owner'])):
            other=select(k,**native)
            fallback=other.plans()
            other.m.update(test.m,ssw_hold15=1)
            assert fallback and fallback==other.plans(),(k,other.plans())
        click(test,page,key,True)
        assert test.plans()==original and not test.m
        click(test,1501,'ssw_hold15',False)
        assert not test.plans()
    for r,_,_ in _switch15_jobs:
        state=dict(num_unemployed=100,free_housing=5)
        if r=='amenities':
            state['free_amenities']=-1
        else:
            state['flow_'+r]=-1
        test=Run(**state)
        key='ssw_jobs15_'+r
        emergency='restore_'+r
        assert not test.emergency(emergency)
        test.d['has_carrier_flag']=['sst_jobs@owner']
        assert test.emergency(emergency) and test.emergency('prepare_homes')
        click(test,1502,key,False)
        assert not test.emergency(emergency) and test.emergency('prepare_homes')
        click(test,1502,key,True)
        click(test,1501,'ssw_homes15',False)
        assert test.emergency(emergency) and not test.emergency('prepare_homes')
        click(test,1501,'ssw_homes15',True)
        click(test,1501,'ssw_hold15',False)
        assert not test.emergency(emergency) and not test.emergency('prepare_homes')
        click(test,1501,'ssw_hold15',True)
        assert test.emergency(emergency) and not test.m
        assert get(exc['sst_'+emergency],'emergency')=='yes'
    for k in ('capital','urban'):
        for mode,target in enumerate(('balanced','research','foundry','unity')):
            t=select(k)
            t.m=dict(ssw_plan_mode=mode,ssw_plan_months=120)
            old=t.m.copy()
            normal=['sst_normal_'+k]
            assert t.plans()==normal
            click(t,1501,'ssw_focus15',True)
            linked=['sst_focus15_'+k+'_'+target+'_plan'] if mode else normal
            assert t.plans()==linked,(k,mode,t.plans())
            if mode:
                rule=auto[linked[0]]
                assert keys(get(rule,'prio_zones'))[0]=='zone_'+target
                assert get(rule,'prio_districts')==get(auto[normal[0]],'prio_districts')
            other=select('mining')
            other.m.update(t.m)
            assert other.plans()==['sst_normal_mining']
            for data in [dict(free_housing=20),dict(flow_trade=-1),dict(flow_alloys=-1),
                         dict(has_building_construction=True),dict(free_jobs=50),
                         dict(free_amenities=-1),dict(planet_stability=20)]:
                constrained=select(k,**data)
                constrained.m.update(t.m)
                assert not any(a.startswith('sst_focus15_') for a in constrained.plans())
                cases+=1
            t.d.update(is_at_war=True,flow_energy=-1)
            assert t.plans()==['sst_war_'+k+'_energy']
            click(t,1501,'ssw_paused',False)
            assert t.plans()==(['sst_capital_energy'] if k=='capital' else normal)
            click(t,1501,'ssw_paused',True)
            click(t,1503,'ssw_skip15_'+k,False)
            assert not t.plans()
            click(t,1503,'ssw_skip15_'+k,True)
            click(t,1501,'ssw_focus15',False)
            assert t.m==old
    w=select('wilderness',is_at_war=True,flow_energy=-1)
    assert w.plans()==['sst_war_col_wilderness_capital_energy']
    click(w,1505,'ssw_skip15_wilderness',False)
    assert not w.plans()
    return cases
