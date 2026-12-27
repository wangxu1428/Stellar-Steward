"""Golden cases for the national diplomacy effects, isolated from game state."""
def verify_relations10():
    from modsim import Run,parse
    from modbuild import relations10_calc,_dp_rates,_dp_tiers,_dp_proposal,_dp_delta,_dp_speed,_dp_scenario
    # Keep these independent from the parser. A game update should prompt a recheck.
    assert _dp_rates == dict(federation=1,non_aggression_pact=.25,defensive_pact=1,
                             guarantee=.5,research_agreement=.25,migration_pact=.25,
                             commercial_pact=.25,waystation_pact=.25)
    assert (_dp_proposal,_dp_delta,_dp_speed,_dp_scenario) == (50,5,.25,.15)
    assert len(_dp_tiers)==15
    script = parse('\n'.join(relations10_calc()))
    def sample(mode=0,months=60,gap=0,**d):
        r=Run(**d)
        r.m.update(sst_plan_mode=mode,sst_plan_months=months,sst_plan_gap=gap)
        r.execute(script)
        z={k[6:]:v for k,v in r.m.items() if k.startswith('sst_dp')}
        assert z['saving']==0 and (z['best']==0)==(z['count']==0)
        assert not z['urgent'] or z['best']==1
        return z
    assert sample()['count']==0
    assert sample(stock_influence=0,flow_influence=-4)['urgent']==0
    assert sample(gap=24,mode=2)['need']==0
    def contact(*triggers):return {'known':True,**{t:['prev'] for t in triggers}}
    deals=contact('has_defensive_pact','has_non_aggression_pact','is_guaranteeing',
                  'has_research_agreement','has_commercial_pact','has_diplo_migration_treaty','has_waystation_pact')
    first=sample(every_relation=[deals,{**deals,'known':False}],mode=1,months=120)
    assert (first['dues'],first['total'],first['best'])==(2.75,330,6)
    assert sample(every_relation=[deals],has_ascension_perk=['ap_universal_transactions'])['dues']==2.25
    # A third party guaranteeing us never becomes our expense.
    assert sample(every_relation=[dict(known=True,is_guaranteeing=['root'])])['guar']==0
    fed=dict(has_federation=True,has_federation_law=['commercial_pact_yes','fleet_contribution_high_trade'],
             has_federation_perk=['diplomacy_upkeep_1'],has_nomads_dlc=True,
             every_relation=[deals,{**deals,'is_in_federation_with':['prev']}])
    both=sample(mode=2,**fed)
    assert (both['fees'],both['waived'],both['best'])==(5.5,4,5)
    assert (both['pct'],both['coh'],both['cap'])==(30,-.75,3000)
    for k,v,free in [
        ('has_federation_law','research_pact_yes',1),
        ('has_federation_law','free_migration_yes',1),
        ('has_federation_perk','research_federation_passive',1),
        ('has_federation_perk','trade_federation_passive',2)]:
        z=sample(has_federation=True,every_relation=fed['every_relation'],
                 has_nomads_dlc=True,**{k:[v]})
        assert (z['waived'],z['dues'])==(free,5.5-free/4)
    for law in _dp_tiers:
        tier=['none','low','medium','high'].index(law.split('_')[2])
        z=sample(mode=2,has_federation=True,has_federation_law=[law])
        assert (z['pct'],z['cap'],z['coh'])==(10*tier,1000*tier,-.25*tier)
        assert z['best']==(5 if tier else 0)
    assert sample(has_federation=True,mode=2)['pct']==-1
    assert sample(has_federation=True,federation_cohesion=-.01)['best']==3
    assert sample(has_federation=True,federation_cohesion=0)['best']==0
    debt=dict(every_relation=[deals],flow_influence=-.5,stock_influence=45)
    assert sample(months=60,**debt)['best']==0
    watch=sample(months=120,**debt)
    assert (watch['best'],watch['urgent'],watch['end'],watch['left'])==(1,0,-15,90)
    assert sample(months=240,**{**debt,'stock_influence':.5})['urgent']==1
    assert sample(months=240,**{**debt,'stock_influence':.51})['urgent']==0
    assert sample(months=240,**{**debt,'stock_influence':.51})['left']==2
    assert sample(months=240,**{**debt,'stock_influence':0,'flow_influence':0})['urgent']==0
    me=sample(is_subject=True,is_specialist_subject=True,gap=4,stock_influence=40)
    assert (me['best'],me['own'],me['sub'],me['spec'],me['need'],me['cost'])==(4,1,0,1,27,10)
    subjects=[{'has_loyalty':-.1,'is_specialist_subject':True},{'has_loyalty':0},{'has_loyalty':50}]
    sub=sample(every_subject=subjects,stock_influence=100,gap=15)
    assert (sub['best'],sub['count'],sub['disloyal'],sub['spec'],sub['cost'],sub['need'])==(2,2,1,1,0,100)
    mixed=sample(**fed,gap=15,every_subject=subjects,flow_influence=-1,stock_influence=1,
                 mode=1,federation_cohesion=-.1)
    assert (mixed['best'],mixed['count'],mixed['urgent'])==(1,6,1)
    # Exercise native descriptions, option cleanup and persistent-variable survival.
    for d in [{},{'is_subject':True},dict(has_federation=True),
              dict(every_subject=subjects,**fed),dict(**debt)]:
        for i in range(621,625):
            r=Run(**d)
            r.m['ssw_plan_months']=60
            r.page(i)
            r.choose(i,'sst_plan_home' if i==621 else 'sst_nav_621')
            assert r.m['ssw_plan_months']==60
    print('Diplomacy checks passed, 15 fleet laws, waivers, urgency, subjects and 4 pages')
