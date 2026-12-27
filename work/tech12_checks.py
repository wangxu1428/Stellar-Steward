"""Game-independent checks for the full prerequisite graph and the live reverse traversal."""
def verify_tech12():
    from modbuild import (tech12_numeric,tech12_rows as rows,dt12_index as ids,tech12_targets as targets,
                          tech12_stats,tech12_calc,dt12_use,game)
    from modsim import Run,parse
    import re
    runs=0
    assert tech12_stats==dict(nodes=683,edges=617,or_nodes=19,or_groups=21,depth=9,zero=107,conditional=164,
                              no_cost=15,no_weight=38,targets=14,live=76)
    data=tech12_numeric()
    assert len(data['nodes'])==len(set(data['order']))==len(ids)==683
    assert data['targets']==[ids[k] for k in targets]
    assert set(data['order'])==set(range(683))
    assert all(isinstance(v,(int,float)) for r in data['nodes'] for v in r)
    assert sum(g==0 for i,p,g in data['edges'])==570
    assert sum(g>0 for i,p,g in data['edges'])==47
    assert 'null_void_beam' in ids and data['nodes'][ids['null_void_beam']][:4]==(0,1250,2,0)
    assert data['nodes'][ids['tech_solar_panel_network']][1]==-1
    assert data['nodes'][ids['tech_dyson_sphere']][4]&4
    assert data['nodes'][ids['tech_mega_engineering']][4]&4==0
    # Independently read direct prerequisites, without using the module's block parser.
    source={}
    for f in (game/'common/technology').glob('*.txt'):
        text=re.sub(r'#.*','',f.read_text('utf-8-sig'))
        for match in re.finditer(r'(?ms)^(\w+)\s*=\s*\{(.*?)^\}',text):
            source[match[1]]=match[2]
    assert set(source)==set(ids)
    closure={}
    order=data['order']
    for i in order:
        key=rows[i]['key']
        pre=re.search(r'(?m)^\s*prerequisites\s*=\s*\{((?:[^{}]|\{[^{}]*\})*)\}',source[key])
        names=set(re.findall(r'\w+',pre[1]))-{'OR'} if pre else set()
        parents={ids[x] for x in names}
        assert parents=={p for n,p,g in data['edges'] if n==i}
        closure[i]=parents.union(*(closure[p] for p in parents))
        assert closure[i]==rows[i]['ancestors'] and i not in closure[i]
    for lang in ('simp_chinese','english'):
        available=set()
        for f in (game/'localisation'/lang).rglob('*.yml'):
            available.update(re.findall(r'(?m)^\s*(\w+):',f.read_text('utf-8-sig')))
        assert {rows[i]['key'] for i in dt12_use}|{'tech_luxuries_1'}<=available
    assert len('\n'.join(tech12_calc()))<140000
    labels={rows[i]['key'] for i in dt12_use}
    def run(goal,known=(),eligible=(),market=True,**flags):
        nonlocal runs
        cfg=dict(has_technology=known,can_research_technology=eligible,has_country_flag=['has_market_access'] if market else [],
                 has_megacorp_dlc=True,has_federations_dlc=True,has_apocalypse_dlc=True)
        r=Run(**(cfg|flags))
        r.m.update(ssw_plan_months=120)
        if goal:
            page=822 if goal in (1,2,3,4,5,6,9) else 823
            r.page(page)
            r.choose(page,'sst_dt12_pick_'+str(goal))
            assert r.m['ssw_dt12_once']==goal
        z=r.page(821)
        assert 'ssw_dt12_once' not in r.m and z['dtcan']+z['dtblocked']<=z['dtnum']
        if goal:assert z['dtgoal']==goal and '$'+targets[goal-1]+'$' in r.text
        if z['dtnext']:
            name=rows[int(z['dtnext'])-1]['key']
            assert name in eligible and name not in known and '$'+name+'$' in r.text
        r.choose(821,'sst_close')
        assert r.m=={'ssw_plan_months':120}
        runs+=1
        return z
    # Independent forward recursion with branch-specific requirements. Count each unmet ancestor once.
    for n,key in enumerate(targets,1):
        for bio in (False,True):
            for nomad in (False,True):
                if nomad and n in (3,9,10):continue
                for known in (set(),{rows[i]['key'] for i in dt12_use if rows[i]['flags']&1},labels):
                    reach={}
                    def visit(k,d):
                        if k in known or reach.get(k,0)>=d:return
                        reach[k]=d
                        t=rows[ids[k]]
                        for x in t['pre']:visit(x,d+1)
                        for group in t['anypre']:
                            if set(group)&known:continue
                            if group[0]=='tech_starbase_5':branch=group[int(nomad)]
                            elif group[0]=='tech_stingers':branch=group[int(not bio)]
                            else:branch=group[int(bio)]
                            visit(branch,d+1)
                    visit(key,1)
                    result=run(n,known,labels,country_uses_bio_ships=bio,is_nomadic=nomad)
                    assert (result['dtnum'],result['dtdepth'])==(len(reach),max(reach.values(),default=0)),(n,bio,nomad,reach,result)
                    assert result['dtbase']==sum(rows[ids[k]]['cost'] for k in reach)
                    assert result['dtdone']==int(key in known)
                    assert result['dtunknown']==0
                    for k,d in reach.items():assert result['dtn'+str(ids[k])]==d
    lab=['tech_basic_science_lab_1','tech_colonial_centralization']
    no=run(1,lab,['tech_basic_science_lab_2'],market=False)
    assert (no['dtcan'],no['dtblocked'],no['dtreason'])==(0,1,2)
    yes=run(1,lab+['tech_exotic_gases'],['tech_basic_science_lab_2'],market=False)
    assert yes['dtnext']==ids['tech_basic_science_lab_2']+1
    assert run(1,lab,[])['dtnext']==0
    assert run(4,['tech_basic_industry','tech_colonial_centralization'],['tech_alloys_1'],market=False)['dtreason']==1
    assert run(4,['tech_alloys_1','tech_colonial_centralization'],['tech_global_production_strategy'],country_uses_consumer_goods=True)['dtreason']==3
    assert run(6,['tech_mega_engineering','tech_hyper_drive_3'])['dtreason']==4
    # If a predecessor was already granted outside the normal path, skip its entire branch.
    assert run(3,['tech_mega_engineering'],['tech_science_nexus'])['dtnum']==1
    cross=run(3,['tech_starbase_5','tech_zero_point_power','tech_stingers'],['tech_mega_engineering'],country_uses_bio_ships=False)
    assert cross['dtnum']==2 and cross['dtnext']==ids['tech_mega_engineering']+1
    assert run(0,[],labels,is_at_war=True)['dtgoal']==9
    assert run(0,[],labels,is_at_war=True,has_federations_dlc=False)['dtgoal']==7
    assert run(0,[],labels)['dtgoal']==1
    assert run(0,labels,labels)['dtgoal']==0
    r=Run()
    r.page(824)
    r.choose(824,'sst_close')
    return runs+1
