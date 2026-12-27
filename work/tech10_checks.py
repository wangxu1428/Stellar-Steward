"""Isolated, synthetic country tests for the generated technology advisory scripts."""
def verify_tech10():
    import re
    from modsim import Run,parse
    from modbuild import tech10_calc,tech10_rows,game
    rows=tech10_rows
    assert len(rows)==47 and len({r['key'] for r in rows})==42
    labels={r['label'] for r in rows}
    assert len(labels)==len(rows)
    for language in ('simp_chinese','english'):
        names=set()
        for f in (game/'localisation'/language).rglob('*.yml'):
            names.update(re.findall(r'(?m)^\s*(tech_\w+):',f.read_text('utf-8-sig')))
        assert labels.union(*(r['pre'] for r in rows))<=names
    script=parse('\n'.join(tech10_calc(with_staff=True)))
    runs=0
    def sample(available=(),known=(),mode=0,short=0,gap=0,staff=100,horizon=60,slow=0,warf=0,wara=0,**case):
        nonlocal runs
        data=dict(empire_size=100,flow_physics_research=100,flow_society_research=100,
                  flow_engineering_research=100,has_technology=known,can_research_technology=available)
        r=Run(**(data|case))
        r.m.update(sst_short=short,sst_plan_gap=gap,sst_plan_mode=mode,sst_plan_slow=slow,sst_plan_months=horizon,
                   sst_warf=warf,sst_wara=wara)
        r.m.update({'sst_staff'+str(k):staff for k in range(6)})
        original=r.m.copy()
        r.execute(script)
        assert all(r.m[k]==v for k,v in original.items())
        assert all(k.startswith('sst_tt') for k in r.m.keys()-original.keys())
        z={k[6:]:v for k,v in r.m.items() if k.startswith('sst_tt')}
        assert z['num']==sum(z['n'+str(i)] for i in range(3))
        ranked=z['num']-z['idle']-z['blocked']
        assert 0<=z['pickcount']<=ranked-z['long']
        assert bool(z['best'])==(ranked>0) and bool(z['runner'])==(ranked>1)
        assert bool(z['pickcount'])==(z['prio']>1)
        if z['runner']:
            assert z['best']!=z['runner'] and (z['prio'],-z['months'])>=(z['rprio'],-z['rmonths'])
        runs+=1
        return z
    # Each branch must be selectable, disappear when learned, and fail missing prerequisites.
    for i,t in enumerate(rows,1):
        flags={k:v=='yes' for k,v in re.findall(r'(\w+) = (yes|no)',t['gate'])}
        avail=[t['key']]
        pre=t['pre']
        chosen=sample(avail,pre,**flags)
        assert (chosen['num'],chosen['best'])==(1,i),t
        assert chosen['cost']==t['cost'] and chosen['days']>0
        assert sample(avail,(*pre,t['key']),**flags)['num']==0
        assert sample([],pre,**flags)['num']==0
        for j in range(len(pre)):
            assert sample(avail,pre[:j]+pre[j+1:],**flags)['num']==0
        for k,v in flags.items():
            assert sample(avail,pre,**(flags|{k:not v}))['best']!=i
    def name(z,field='best'):
        return rows[int(z[field])-1]['label'] if z[field] else ''
    ai='tech_administrative_ai'
    unity='tech_planetary_unification'
    hull='tech_corvette_build_speed'
    yard='tech_refit_standards'
    forge='tech_advanced_metallurgy_1'
    opts=[ai,unity,hull,yard,forge]
    pre=['tech_basic_science_lab_1','tech_planetary_government','tech_corvettes',
         'tech_interstellar_fleet_traditions','tech_ship_armor_2','tech_alloys_1']
    assert name(sample(opts,pre,mode=1))==ai
    u=sample(opts,pre,mode=3)
    assert name(u)==unity and name(u,'runner')==ai and u['rgain']==750
    a=sample(opts,pre,mode=2,short=1)
    assert name(a)==yard and name(a,'runner')==hull
    assert name(sample(opts,pre,mode=2,gap=10))==forge
    two=sample(opts,pre,short=1,gap=1)
    assert name(two)==forge and name(two,'runner')==yard
    assert name(sample(opts,pre,short=1,gap=1,flow_society_research=300))==yard
    assert sample([forge],pre,gap=1,staff=0)['idle']==1
    assert sample([forge],pre,gap=1,flow_engineering_research=0)['blocked']==1
    bio=sample([hull,'tech_mauler_build_speed'],[*pre,'tech_maulers'],country_uses_bio_ships=True,short=1)
    assert bio['num']==1 and name(bio)=='tech_mauler_build_speed'
    assert name(sample([hull],pre,is_beastmasters_empire=True))=='tech_small_space_fauna_build_speed'
    mega='tech_mega_shipyard'
    assert not sample([mega],['tech_mega_engineering'])['best']
    assert not sample([mega],['tech_mega_engineering'],has_federations_dlc=True,is_nomadic=True)['best']
    for h,priority in [(60,1),(120,1),(240,3)]:
        m=sample([mega],['tech_mega_engineering'],has_federations_dlc=True,horizon=h,short=1)
        assert name(m)==mega and m['prio']==priority and m['months']==240 and m['cost']==24000
    timed=sample([ai],pre,mode=1,empire_size=600,**{
        'modifier:empire_size_penalty_mult':-.5,'modifier:tech_cost_empire_size_mult':-.5,
        'modifier:all_technology_research_speed':.20,'modifier:country_physics_tech_research_speed':.05})
    assert (timed['cost'],timed['months'],timed['days'],timed['gain'])==(1250,10,300,750)
    assert sample([ai],pre,**{'modifier:all_technology_research_speed':-1})['blocked']==1
    assert sample([ai],pre,flow_physics_research=10)['gain']==0
    for stock,rank,late in ((8,6,0),(2,3,1),(20,3,0)):
        shortage=sample(['tech_power_plant_2'],['tech_power_plant_1'],flow_physics_research=300,
                        stock_energy=stock,flow_energy=-2)
        assert (shortage['prio'],shortage['late'])==(rank,late)
    # A 100-food replacement bill is due in months 3 and 6. A zero balance still clears it.
    for bank,rate,cut,rank,late in ((0,500,2,6,0),(0,400,2,5,1),(40,200,5,6,0),(80,200,6,5,0)):
        food=sample(['tech_eco_simulation'],['tech_industrial_farming'],country_uses_bio_ships=True,
            flow_society_research=rate,stock_food=bank,flow_food=20,warf=100)
        assert (food['deadline1'],food['prio'],food['late'])==(cut,rank,late)
    steel=sample([forge],pre,flow_alloys=20,stock_alloys=0,wara=100,flow_engineering_research=1000)
    assert (steel['deadline3'],steel['prio'])==(2,6)
    for cardset in ([],[ai],[ai,unity]):
        r=Run(can_research_technology=cardset,has_technology=pre,flow_physics_research=100,
            flow_society_research=100,flow_engineering_research=100)
        r.m.update(ssw_plan_mode=1,ssw_plan_months=120)
        for i in (631,632,633):
            result=r.page(i)
            assert result['ttnum']==len(cardset)
            if i==631 and cardset:assert '$'+ai+'$' in r.text
            if i==632 and unity in cardset:assert '$'+unity+'$' in r.text
            r.choose(i,'sst_close')
            assert r.m==dict(ssw_plan_mode=1,ssw_plan_months=120)
            runs+=1
    return runs
