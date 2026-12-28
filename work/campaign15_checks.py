"""Validate the actual generated advice, its links and temporary state."""
def verify_campaign15():
    import re
    from itertools import product
    from modbuild import db, cg15_origins, loc
    from modsim import Run,ev,get,allv,flatten
    from modcheck import expand_joint
    origins=set(re.findall(r'(?m)^(origin_\w+)\s*=',db('governments/civics/00_origins.txt')))
    classified=['origin_'+name for keys,_,_ in cg15_origins for name in keys.split()]
    assert len(classified)==len(set(classified))==64 and set(classified)==origins
    count=0
    def visit(i,mode=0,**scenario):
        nonlocal count
        r=Run(**scenario)
        r.m.update(ssw_plan_mode=mode,ssw_plan_months=120,ssw_paused=1)
        before=dict(r.m)
        state=r.page(i)
        assert all(name.startswith('cg') for name in state)
        descriptions=[get(v,'text') for v in allv(ev[i],'desc') if r.test(get(v,'trigger'))]
        assert len(descriptions)==1
        zh,en=loc[descriptions[0]]
        assert zh and en
        dest=None
        if i==1601:
            selected=[o for o in allv(ev[i],'option') if get(o,'name').startswith('sst_cg_open_')
                      and r.test(get(o,'trigger'))]
            assert len(selected)==1
            target=get(get(selected[0],'hidden_effect'),'country_event')
            dest=int(get(target,'id').split('.')[-1])
            assert dest in ev
            r.choose(i,get(selected[0],'name'))
        else:r.choose(i,'sst_close')
        assert r.m==before,(i,r.m,before)
        count+=1
        return state,dest,zh
    for i in range(1601,1606):
        for body in [get(ev[i],'immediate')]+[get(o,'hidden_effect') for o in allv(ev[i],'option')]:
            for key,_,v in flatten(list(expand_joint(body))):
                if key=='which' or key=='clear_variable': assert v.startswith('sst_cg'),(i,key,v)
                assert not key.startswith(('add_','set_country_','create_','assign_','remove_'))
    for y,m in product((0,19,20,49,50,99,100,400),range(4)):
        stage=sum(y>=boundary for boundary in (20,50,100))
        a,dest,_=visit(1601,m,years_passed=y)
        b,_,z=visit(1602,m,years_passed=y)
        assert a['cgage']==b['cgage']==stage and a['cgmode']==b['cgmode']==m
        assert z.count('▶')==1
        assert dest==((1604,1001,515,1605)[stage],1401,1605,504)[m]
    assert visit(1601,12)[0]['cgmode']==0
    for i,key in enumerate(('trade','energy','food','minerals','consumer_goods','alloys'),1):
        for stock in (0,6,24,25):
            s,dest,_=visit(1601,1,**{'flow_'+key:-4,'stock_'+key:stock})
            assert s['cggap']==(i if stock<=24 else 0)
            assert dest==(1001 if stock<=24 else 1401)
            if stock<=24:assert s['cgdays']==stock/4 and s['cgnet']==-4
    assert visit(1601,3,stock_trade=7,flow_trade=-2,stock_food=3,flow_food=-3)[0]['cggap']==3
    assert visit(1601,2,stock_trade=2,flow_trade=-2,stock_energy=1,flow_energy=-1)[0]['cggap']==1
    for key in ('situation_planetary_revolt','situation_ideological_revolt'):
        assert visit(1601,2,is_at_war=True,every_situation=[dict(is_situation_type=key)])[1]==1201
    assert visit(1601,3,is_at_war=True)[1]==301
    assert visit(1601,1,is_at_war=True,has_global_flag=['ai_ghost_signal'])[1]==1101
    assert visit(1601,1,has_global_flag=['ai_invasion_ongoing','ai_invasion_defeated'])[1]==1401
    assert visit(1601,2,has_origin=['origin_doomsday'],every_owned_planet=[dict(is_doomsday_planet=True)])[1]==1604
    assert visit(1601,2,has_origin=['origin_doomsday'])[1]==1605
    assert visit(1601,1,has_origin=['origin_synthetic_fertility'])[1]==1604
    assert visit(1601,1,has_origin=['origin_synthetic_fertility'],years_passed=20)[1]==1401
    assert visit(1601,0,has_tradition=['tr_virtuality_1'])[1]==505
    for key in sorted(origins):
        assert key in visit(1604,has_origin=[key])[2]
    assert '未分组' in visit(1604,has_origin=['origin_unknown'])[2]
    for key,zh in [('is_hive_empire','蜂巢'),('is_megacorp','企业'),('is_machine_empire','机械'),
                   ('is_individual_machine','机械'),('is_nomadic','游牧'),('is_wilderness_empire','荒野'),
                   ('is_gestalt','格式塔')]:
        assert zh in visit(1603,**{key:True})[2]
    assert '虚拟' in visit(1603,is_machine_empire=True,has_tradition=['tr_virtuality_1'])[2]
    assert '通用' in visit(1603)[2]
    for bio in (True,False):
        for scenario,phrase in [({'has_global_flag':['ai_ghost_signal']},'肃正'),({'is_at_war':True},'已开战'),
                ({'max_naval_capacity':50,'used_naval_capacity_integer':55},'舰容'),({'flow_alloys':-5},'合金净产'),
                ({'flow_alloys':5},'生物舰食物' if bio else '接战日期'),({'flow_alloys':1,'flow_food':1},'接战日期')]:
            assert phrase in visit(1605,country_uses_bio_ships=bio,**scenario)[2]
    return count
