"""Check the generated country pages and settings without loading a save."""

def verify_hzpages14():
    import re
    from modbuild import (_HZ_PREFS,_HZ_RES,FLOW14_RES,FLOW14_CAP,FLOW14_REASONS,
                          YR14_REASONS,fleet11_req,fleet11_groups,labelteam,preview,loc)
    from modsim import Run,ev,get,allv
    from modcheck import expand_joint
    cases=0
    pages=range(1001,1008)
    def options(i,r=None):
        return [get(o,'name') for o in allv(ev[i],'option') if r is None or r.test(get(o,'trigger',[]))]
    def read(r,i):
        nonlocal cases
        choices=[get(d,'text') for d in allv(ev[i],'desc') if r.test(get(d,'trigger'))]
        assert len(choices)==1,(i,choices)
        cases+=1
        return loc[choices[0]]
    for i in pages:
        assert get(ev[i],'is_triggered_only')=='yes' and options(i)[-1]=='sst_close'
        assert ('sst_nav_'+str(i)) in options(1001 if i!=1001 else 701)
        if i>1001:assert 'sst_nav_1001' in options(i)
        for o in allv(ev[i],'option'):
            for k,_,v in expand_joint(get(o,'hidden_effect')):
                if k=='country_event':
                    assert int(get(v,'id').split('.')[-1]) in ev
                elif k=='clear_variable':
                    assert v.startswith('sst_') or (i==1007 and v in {'ssw_hz'+s for s in _HZ_PREFS})
                else:
                    assert k=='set_variable' and i==1007
                    key=get(v,'which')
                    assert key.startswith('ssw_hz') and int(get(v,'value')) in _HZ_PREFS[key[6:]]
        if i!=1007:
            for d in allv(ev[i],'desc'):
                zh,en=loc[get(d,'text')]
                assert zh!=en
                fields=lambda s:sorted(re.findall(r'\[(?:Root\.|event_target:)[^]]+\]',s))
                assert fields(zh)==fields(en)
    assert {'sst_nav_1101','sst_joint_home'}<=set(options(1001))
    assert 'sst_nav_1001' in options(901)

    # Preferences wrap around. Other planner and war variables must survive.
    flags={'ssw_plan_mode':2,'ssw_live_x':1}
    for name,choices in _HZ_PREFS.items():
        r=Run()
        r.m=flags|{'ssw_hz'+name:-999}
        for n,v in enumerate(choices):
            d=r.page(1007)
            assert d=={'hz'+k:(v if k==name else vs[0]) for k,vs in _HZ_PREFS.items()}
            assert len(options(1007,r))==len(_HZ_PREFS)+3
            r.choose(1007,'sst_hz_'+name+'_'+str(v))
            assert r.m==flags|{'ssw_hz'+name:choices[(n+1)%len(choices)]}
            cases+=1
    r.m=flags|{'ssw_hz'+key:vs[1] for key,vs in _HZ_PREFS.items()}
    r.page(1007)
    r.choose(1007,'sst_hz_defaults')
    assert r.m==flags
    cases+=1

    def page(i,config=None,**kw):
        r=Run(**kw)
        r.m=dict(config or {})
        d=r.page(i)
        text=read(r,i)
        buttons=options(i,r)
        targets=dict(r.targets)
        for k in re.findall(r'\[event_target:(\w+)\.',text[0]):assert k in targets
        if d['hzblock'] or not d['hzok']:
            assert '[event_target:' not in text[0]
            assert not any(k.startswith('sst_view_') for k in buttons)
            assert ('sst_nav_304' in buttons)==bool(d['hzblock'])
            assert ('战损资料不足' if d['hzblock'] else '仅供诊断') in text[0]
            assert ('Loss data incomplete' if d['hzblock'] else 'Diagnostic') in text[1]
        r.choose(i,'sst_close')
        assert r.m==(config or {})
        return d,text,buttons,targets
    for i in range(1001,1007):
        blocked=page(i,is_at_war=True)[0]
        assert blocked['hzblock']==1 and blocked['hztry']==0
        funded=page(i)[0]
        assert funded['hzok']==1 and funded['hzpass']>=1
        failed=page(i,no_market=True,flow_food=-1)[0]
        assert (failed['hzblock'],failed['hzok'],failed['hzwhy'],failed['hzmonth'])==(0,0,4,1)
    d,t,_,_=page(1005,flow_food=-1,price_food=2,stock_trade=48)
    assert (d['hzok'],d['hzneed_food'],d['hzbuy_food'],d['hzbill'],d['hzmin_trade'])==(1,1,1,2,0)
    for k in FLOW14_CAP:
        assert all('[Root.sst_hzneed_'+k+']/[Root.sst_hzbuy_'+k+']' in s for s in t)
    assert '价格会变' in t[0] and 'Prices can change' in t[1]
    d=page(1006,flow_food=-1,price_food=2,stock_trade=47)[0]
    assert (d['hzok'],d['hzmonth'],d['hzgap'],d['hzwhy'])==(0,24,1,6)
    assert page(1006,{'ssw_hzmarket':0},flow_food=-1,price_food=2,stock_trade=48)[0]['hzwhy']==3

    common=dict(is_colony=True,is_controlled_by='owner',sapient_pop_amount=250)
    pop=dict(is_sapient=True,is_unemployed=True,is_pop_category='worker',pop_group_size=100,
             can_work_specific_job=['foundry'])
    source=dict(common,name='Source',num_unemployed=100,free_jobs=0,colony_age=61,every_owned_pop_group=[pop])
    vacancy=dict(has_available_jobs=['foundry'],open_jobs={'foundry':100})
    dest=dict(common,name='Target',num_unemployed=0,free_housing=100,habitability=.2,
              can_colony_receive_auto_migration=True,**vacancy)
    economy=dict(type='default',flow_alloys=-3,flow_minerals=100,no_market=True)
    d,t,_,sites=page(1002,**economy,every_owned_planet=[source|vacancy])
    assert d['hzrole']==1 and sites['sst_laopena_site']=='Source' and 'sst_laopena_site' in t[0]
    d,t,_,sites=page(1003,**economy,stock_energy=100,stock_unity=10,
                     has_policy_flag=['resettlement_allowed'],every_owned_planet=[source,dest])
    assert d['hzbuild']==7 and (sites['sst_mvfrom'],sites['sst_mvto'])==('Source','Target')
    assert 'sst_mvfrom' in t[0] and 'sst_mvto' in t[0]
    site=dict(source,free_building_slots=1,has_any_foundry_zone=True,uses_district_set=['standard'])
    d,t,_,sites=page(1003,**economy,stock_alloys=36,flow_energy=3,has_technology=['tech_basic_industry'],
                     stock_minerals=400,every_owned_planet=[site])
    assert (d['hzbuild'],d['hzm1'],d['hzc1'])==(4,12,400)
    assert sites['sst_la4_site']=='Source' and 'sst_la4_site' in t[0]
    d,t,buttons,_=page(1004,{'ssw_plan_mode':2},uses_standard_ship_sizes=True,
                       has_technology=sorted(set(t for ts in fleet11_req.values() for t in ts)),
                       max_naval_capacity=100,flow_alloys=100,stock_alloys=3000,
                       every_owned_starbase=[dict(modules={'shipyard':3})])
    assert d['hzyard'] and d['hzarrival']<=30*d['hzdeadline']
    assert d['hzarrival']==30*d['hzpay']+d['hzqueue']+d['hzviewduration']+d['hztravel']
    assert d['hzviewneed']==d['yr'+str(int(d['hzyard']))+'_need']>0
    assert {k for k in buttons if k.startswith('sst_view_')}=={'sst_view_'+k for k in fleet11_groups[d['hzid']]}

    # Exercise every localized combination independently of which proposal wins.
    r=Run()
    r.m={'sst_hzblock':0,'sst_hzok':1,'sst_hzyard':1,'sst_hzwant':1,'sst_yr1_why':0}
    for i,team in fleet11_groups.items():
        r.m['sst_hzid']=i
        a,b=read(r,1004)
        assert labelteam(team) in a and labelteam(team,True) in b
        assert set(team)<=set(preview)
    r.m['sst_hzyard']=0
    for i in YR14_REASONS:
        r.m['sst_yr1_why']=i
        a,b=read(r,1004)
        assert '未选增援' in a and 'No reinforcement selected' in b
    r.m.update(sst_hzok=0,sst_hzwhy=7,sst_hzresource=0)
    assert FLOW14_REASONS[7][0] in read(r,1006)[0]
    for i,key in enumerate(FLOW14_RES,1):
        for why in ((1,2) if key in ('unity','influence') else (1,6,8) if key=='trade' else (1,3,4,5)):
            r.m.update(sst_hzwhy=why,sst_hzresource=i)
            for lang,s in enumerate(read(r,1006)):
                assert FLOW14_REASONS[why][lang] in s and _HZ_RES[key][lang] in s
                assert '[Root.sst_hzmin_'+key+']' in s and '[Root.sst_hzend_'+key+']' in s
    return cases
