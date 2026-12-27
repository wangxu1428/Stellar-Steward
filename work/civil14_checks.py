"""Execute generated country events. The game owns the injected pre-start estimate."""

def verify_civil14():
    from itertools import product
    from modbuild import game,db,bracket,civil14_calc,block,loc
    from modsim import Run,parse,ev,get,allv,flatten
    from modcheck import expand_joint
    import re

    def compact(text):
        return ' '.join(text.split())
    # Verify assumptions against the local build, including the difference
    # between the one-time prospective penalty and an existing situation.
    events=compact(re.sub(r'#.*','',(game/'events/unrest_events.txt').read_text('utf-8-sig')))
    annual=events.split('id = unrest.50 ',1)[1].split('id = unrest.54 ',1)[0]
    for item in ('planet_stability < @stabilitylevel2','pop_amount >= 1000','flag = unrest_timer',
                 'days = 360','3_year_owner_change_flag','had_recent_successful_rebellion',
                 'has_active_event = { unrest.55 }','is_doomsday_planet = no','recent_revolt_attempt',
                 'which = value:potential_revolt_situation_monthly_progress_estimation value > 0'):
        assert item in annual,item
    assert 'id = unrest.54 days = 300 random = 59' in events and 'id = unrest.54 days = 1880 random = 180' in events
    assert 'unrest.50' in bracket(db('on_actions/00_on_actions.txt'),'on_colony_yearly_pulse')
    values=db('script_values/00_script_values.txt')
    estimate='potential_revolt_situation_monthly_progress_estimation'
    initial=compact(bracket(values,estimate))
    ongoing=compact(db('inline_scripts/situations/revolt_monthly_progress.txt'))
    assert '|ALTERED_STABILITY|-10|' in initial and 'ALTERED_STABILITY' not in ongoing
    assert all('num_unemployed >= 200' in rule and 'planet_garrison_strength > 200' in rule
               for rule in (initial,ongoing))
    assert 'planet_stability > @stabilitylevel3' in ongoing
    levels=compact(db('scripted_variables/00_scripted_variables.txt'))
    assert '@stabilitylevel2 = 25 ' in levels and '@stabilitylevel3 = 40 ' in levels
    rules=compact(bracket(db('situations/02_strategic_situations.txt'),'situation_planetary_revolt'))
    assert rules.count('planet_stability_add = -10')==4
    assert 'is_gestalt = no } } consumer_goods = 20' in rules
    assert 'is_gestalt = yes } } unity = 30' in rules
    assert 'planet_soldiers_trade_upkeep_add = 1' in rules and 'upkeep = { unity = 30 }' in rules

    body=parse(block(civil14_calc()))
    assert sum(k=='every_owned_planet' for k,_,_ in body)==1
    assert sum(k=='every_situation' for k,_,_ in body)==1
    for k,_,v in flatten(body):
        if k.endswith('_variable') and k!='check_variable':
            name=get(v,'which') if isinstance(v,list) else v
            assert name.startswith('sst_cv')
        assert not k.startswith(('add_','remove_','start_','create_','resettle_','set_country_flag','set_carrier_flag'))
    for i in range(1201,1204):
        opts=allv(ev[i],'option')
        assert get(opts[-1],'name')=='sst_close' and 'sst_nav_1001' in [get(o,'name') for o in opts]
        for o in opts:
            assert all(k=='country_event' or (k=='clear_variable' and v.startswith('sst_cv'))
                       for k,_,v in expand_joint(get(o,'hidden_effect')))

    cases=0
    def world(name='Colony',**extra):
        return dict(name=name,is_colony=True,is_controlled_by='owner',is_owned_by='root',
                    planet_stability=20,pop_amount=1000,planet_garrison_strength=200,
                    any_owned_species=[dict(species_has_happiness_with_owner='root')])|{estimate:2}|extra
    def live(target,approach='do_nothing',**extra):
        values=dict(is_situation_type='situation_planetary_revolt',situation_progress=50,
                    situation_monthly_progress=-2,current_situation_approach='approach_revolt_'+approach)
        if target is not None:values['target']=target
        return values|extra
    def trial(*worlds,i=1201,situations=(),**extra):
        nonlocal cases
        sim=Run(**(dict(type='default',every_owned_planet=worlds,every_situation=situations)|extra))
        sim.m={'ssw_hzmarket':1,'ssw_plan_mode':2}
        result=sim.page(i)
        assert all(k.startswith('cv') for k in result)
        d={k[2:]:v for k,v in result.items()}
        site=sim.targets.get('sst_cvsite')
        assert bool(site)==bool(d['kind'])
        descriptions=[get(x,'text') for x in allv(ev[i],'desc') if sim.test(get(x,'trigger'))]
        assert len(descriptions)==1
        zh,en=loc[descriptions[0]]
        for s in (zh,en):
            assert ('[event_target:sst_cvsite.GetName]' in s)==bool(site and i!=1203)
            assert all(k in sim.m for k in re.findall(r'\[Root\.(sst_\w+)\]',s))
        sim.choose(i,'sst_close')
        assert sim.m=={'ssw_hzmarket':1,'ssw_plan_mode':2}
        cases+=1
        return d,site,zh

    d,site,_=trial(world(is_colony=False),world(is_under_colonization=True),
                   world(is_controlled_by='other'),world(planet_stability=25))
    assert (d['held'],d['controlled'],d['new'],d['low'],site)==(2,1,1,0,None)
    assert trial(world())[0]['kind']==3
    assert trial(world(),is_gestalt=True)[0]['kind']==3
    assert trial(world(any_owned_species=[]),is_gestalt=True)[0]['kind']==3
    for excluded in (dict(is_planet_class='pc_cosmogenesis_world'),dict(pop_amount=999),
                     dict(has_ground_combat=True),dict(has_orbital_bombardment=True),
                     dict(has_carrier_flag=['3_year_owner_change_flag']),
                     dict(has_carrier_flag=['recent_revolt_attempt']),dict(is_doomsday_planet=True),
                     dict(any_owned_species=[]),{estimate:0},{estimate:-1}):
        d,_,_=trial(world(**excluded))
        assert (d['kind'],d['low'],d['eligible'])==(1,1,0),excluded
    for excluded in (dict(type='awakened_fallen_empire'),dict(has_active_event=['unrest.55']),
                     dict(has_country_flag=['had_recent_successful_rebellion'])):
        assert trial(world(),**excluded)[0]['kind']==1
    timer=dict(has_carrier_flag=['unrest_timer'])
    restored=world('Recovered',planet_stability=55,**timer)
    d,_,text=trial(restored)
    assert d['kind']==2 and '剩余天数未知' in text
    assert trial(world(**timer,is_doomsday_planet=True),has_active_event=['unrest.55'])[0]['kind']==4
    d,site,_=trial(world('Low',**{estimate:8}),restored,world('Timed',**timer))
    assert (d['eligible'],d['ticking'],d['timers'],site)==(1,1,2,'Timed')
    for order in (False,True):
        worlds=[world('B',**{estimate:4}),world('A',planet_stability=11,**{estimate:4})]
        if order:worlds.reverse()
        assert trial(*worlds)[1]=='A'
    assert trial(world(planet_stability=34,has_modifier=['instability_join_revolt']))[0]['kind']==5
    assert trial(world(planet_stability=35,has_modifier=['instability_join_revolt']))[0]['kind']==0

    # An absent injected estimate is a deliberate tripwire. Looking it up
    # during a real revolt would apply the onset adjustment a second time.
    target=world('Focal',**timer)
    target.pop(estimate)
    d,site,_=trial(target,world('Other'),situations=[live(target)])
    assert (d['kind'],d['stability'],d['progress'],d['rate'],d['eligible'],d['ticking'],site)==(6,20,50,-2,0,0,'Focal')
    assert trial(target,situations=[live(target,is_situation_type='situation_ideological_revolt')])[0]['kind']==7
    for missing in (None,world(is_owned_by='other'),world(is_controlled_by='other'),world(is_under_colonization=True)):
        d,site,_=trial(target,situations=[live(missing)])
        assert (d['kind'],d['live'],d['case'],site)==(0,1,0,None)
    assert trial(world(),situations=[live(None,is_situation_type='other')])[0]['kind']==3
    assert trial(target,situations=[live(target),live(world('Urgent'),situation_progress=93)])[1]=='Urgent'
    assert trial(target,situations=[live(target),live(world('Rising'),situation_monthly_progress=2)])[1]=='Rising'
    assert trial(target,situations=[live(target,'unknown')],i=1203)[0]['case']==0
    for updates,keyword in ((dict(free_amenities=-1),'舒适度岗位'),(dict(num_unemployed=200),'失业达到'),
                            (dict(free_housing=-1),'先补住房'),(dict(planet_garrison_strength=200),'调入陆军'),
                            (dict(planet_garrison_strength=201),'人口权利')):
        assert keyword in trial(world(**updates),i=1202)[2]
    assert '周年检查' in trial(i=1202)[2]
    assert '收支平衡' in trial(i=1202,flow_consumer_goods=-6)[2]

    # For each single choice compare observed net, projected balances, and
    # exact depletion at 12 months. Rates in the active policy already include it.
    for gestalt,approach,(flow,stock) in product((False,True),
            (None,'do_nothing','distribute_amenities','crackdown'),((30,0),(0,0),(-2,24),(-2,23),(10,240))):
        active=[] if approach is None else [live(target,approach)]
        d,_,_=trial(target if active else world(),i=1203,situations=active,
                    is_gestalt=gestalt,stock_consumer_goods=stock,stock_unity=stock,
                    flow_consumer_goods=flow,flow_unity=flow)
        assert d['basec']==d['baseu']==stock+12*flow
        assert d['drainc']==d['drainu']==max(0,-flow)
        shared=gestalt and approach in ('distribute_amenities','crackdown')
        for mode,selected,cost in [('dist','distribute_amenities',30 if gestalt else 20),('crack','crackdown',30)]:
            net=flow-(0 if shared or selected==approach else cost)
            end=stock+12*net
            assert (d[mode+'net'],d[mode+'end'],d[mode+'state'])==(net,end,1 if net>=0 else 2 if end>=0 else 3)
    d,_,_=trial(world(),i=1203,stock_consumer_goods=240,flow_consumer_goods=0,stock_unity=100,flow_unity=30)
    assert (d['distend'],d['diststate'],d['crackend'],d['crackstate'])==(0,2,100,1)
    # Running the calculator beside another ledger must leave it untouched.
    sim=Run()
    previous={'sst_hzok':1,'sst_hzmin_consumer_goods':-111,'sst_jbalance_unity':127,'ssw_hzroom':50}
    sim.m=dict(previous)
    sim.execute(body)
    assert {k:v for k,v in sim.m.items() if not k.startswith('sst_cv')}==previous
    return cases+1
