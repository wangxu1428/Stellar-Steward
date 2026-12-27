"""Verify the emitted route program against a separate bounded search on synthetic empires."""
def verify_tech11():
    import math,re
    from modsim import Run,parse
    from modbuild import tech11_rows as rows,tech11_paths as paths,tech11_calc,tech10_calc
    assert len(rows)==54 and len(paths)==len(set(paths))==114
    assert {len(p) for p in paths}=={1,2,3}
    assert {p[0] for p in paths if len(p)==1}==set(range(1,55))
    for p in paths:
        for x,y in zip(p,p[1:]):
            a,b=rows[x-1],rows[y-1]
            assert a['key'] in b['pre'] or any(a['key'] in g for g in b['anypre'])
    input_program=parse('\n'.join(tech10_calc(with_staff=True)))
    route_program=parse('\n'.join(tech11_calc()))
    branch_program=parse('\n'.join(tech11_calc(True)))
    runs=0
    def sample(cards,known=(),war=0,mode=0,months=240,rates=(100,100,100),short=0,gap=0,staff=100,**flags):
        nonlocal runs
        c=dict(empire_size=100,can_research_technology=cards,has_technology=known,
               flow_physics_research=rates[0],flow_society_research=rates[1],flow_engineering_research=rates[2])
        r=Run(**(c|flags))
        r.m.update(sst_plan_months=months,sst_jwar=war,sst_plan_mode=mode,sst_short=short,sst_plan_gap=gap,sst_plan_slow=0)
        r.m.update({'sst_staff'+str(i):staff for i in range(6)})
        r.execute(input_program)
        snapshot=r.m.copy()
        r.execute(route_program)
        assert all(r.m[k]==v for k,v in snapshot.items())
        assert all(k.startswith('sst_rt') for k in r.m.keys()-snapshot.keys())
        z={k[6:]:v for k,v in r.m.items() if k.startswith('sst_rt')}
        count=far=0
        choices=[{} for _ in range(3)]
        best=None
        for index,p in enumerate(paths,1):
            if rows[p[0]-1]['key'] not in cards:continue
            own=set(known)
            speed=gain=0.
            date=0
            ranks=[]
            dates=[]
            for i in p:
                t=rows[i-1]
                if t['key'] in own or set(t['pre'])-own or any(not own.intersection(g) for g in t['anypre']):break
                if any(bool(flags.get(k,False))!=(v=='yes') for k,v in re.findall(r'(\w+) = (yes|no)',t['gate'])):break
                g=t['group']
                if not staff and g in ('food','alloys','energy','minerals'):break
                a=('physics','society','engineering').index(t['area'])
                boost=max(0,1+flags.get('modifier:all_technology_research_speed',0)+flags.get('modifier:country_'+t['area']+'_tech_research_speed',0))
                if rates[a]<=0 or boost<=0:break
                scale=1+.002*max(0,flags.get('empire_size',100)-100)
                date+=math.ceil(t['cost']*scale/(rates[a]*(boost+speed)))
                dates.append(date)
                speed+=t['speed']
                gain+=t['speed']*max(0,months-date)*sum(rates)
                rank=snapshot.get('sst_ttrank'+g,1)
                if g in ('frame','fleet','yard','hull','navy','mega'):
                    if mode==2:rank=max(rank,3)
                    if war:rank=max(rank,4 if g in ('yard','hull') else 3 if g in ('frame','navy') else 2)
                if g=='engineering' and short:rank=max(rank,2)
                if g=='alloys' and gap:rank=max(rank,5)
                ranks.append(rank)
                own.add(t['key'])
            else:
                if date>months:
                    far+=1
                    continue
                count+=1
                top=max(ranks)
                key=(top,gain,ranks.count(top) if top>1 else 0,-date,-index)
                area=('physics','society','engineering').index(rows[p[0]-1]['area'])
                choices[area][p[0]]=max(choices[area].get(p[0],((),0)),(key,dates[0]))
                if best is None or key>best[0]:best=(key,p,dates)
        assert (z['count'],z['far'])==(count,far),(z,count,far,c,flags)
        if best:
            (tier,gain,hits,d,i),route,dates=best
            assert (z['best'],z['first'],z['months'],z['len'])==(-i,route[0],-d,len(route)),(best,z)
            assert (z['prio'],z['hits'])==(tier,hits) and abs(z['gain']-gain)<=.05001
            assert [z['m'+str(j)] for j in range(1,4)]==dates+[0]*(3-len(dates))
        else:assert not any(z[k] for k in ('best','first','months','gain','len','hits','prio'))
        r.m=dict(snapshot)
        r.execute(branch_program)
        assert all(r.m['sst_rt'+k]==v for k,v in z.items())
        for a,scores in enumerate(choices):
            ranking=sorted(scores,key=lambda k:scores[k][0],reverse=True)
            for j,letter in enumerate('xy'):
                prefix='sst_rc'+str(a)+letter
                chosen=ranking[j] if len(ranking)>j else 0
                assert r.m[prefix+'first']==chosen
                if chosen:
                    shape,first=scores[chosen]
                    assert r.m[prefix+'id']==-shape[-1] and r.m[prefix+'m1']==first
        runs+=1
        return z
    # Each first step has a card gate. Later steps are intentionally absent from cards.
    for p in paths:
        flags={}
        need=set()
        for x in p:
            t=rows[x-1]
            flags.update({k:v=='yes' for k,v in re.findall(r'(\w+) = (yes|no)',t['gate'])})
            need.update(t['pre'])
            for group in t['anypre']:
                if not set(group).intersection(rows[j-1]['key'] for j in p):need.add(group[0])
        need.difference_update(rows[j-1]['key'] for j in p)
        z=sample([rows[p[0]-1]['key']],need,rates=(1500,1500,1500),**flags)
        assert z['count']>=len(p),(p,z)
    ai='tech_administrative_ai'
    base='tech_basic_science_lab_1'
    logic='tech_self_aware_logic'
    assert sample([], [base])['count']==0
    assert sample([ai])['count']==0
    assert sample([ai],[ai,base])['count']==0
    assert sample([ai],[base],rates=(0,200,100))['count']==0
    full=sample([ai],[base],mode=1)
    assert (full['m1'],full['m2'],full['m3'],full['gain'])==(10,34,111,5385)
    assert rows[paths[int(full['best'])-1][-1]-1]['key']=='tech_sapient_ai'
    gest=sample([ai],[base],mode=1,is_gestalt=True)
    assert rows[paths[int(gest['best'])-1][-1]-1]['key']=='tech_positronic_implants'
    short=sample([ai],[base],mode=1,months=60)
    assert (short['len'],short['count'],short['far'],short['gain'])==(1,2,1,750)
    suffix=sample([logic],[ai,base],mode=1)
    assert (suffix['len'],suffix['m1'],suffix['m2'])==(2,25,105)
    assert sample([ai],[base],months=9)['far']==3
    assert sample([ai],[base],months=10)['count']==1
    assert sample([ai],[base],empire_size=600,months=60)['m1']==20
    assert sample([ai],[base],**{'modifier:country_physics_tech_research_speed':.25})['m1']==8
    assert sample(['tech_mining_1'],['tech_basic_industry'],staff=0)['count']==0
    opts=[ai,'tech_refit_standards']
    pre=[base,'tech_interstellar_fleet_traditions']
    assert sample(opts,pre)['first']==1
    assert sample(opts,pre,war=1)['first']!=1
    assert sample(opts,pre,mode=2,short=20)['prio']==5
    mega='tech_mega_engineering'
    req=['tech_zero_point_power','tech_battleships','tech_starbase_5']
    for j in range(3):assert sample([mega],req[:j]+req[j+1:])['count']==0
    assert sample([mega],req,short=1,rates=(100,200,200))['count']==1
    m=sample([mega],['tech_zero_point_power','tech_stingers','tech_arkship_tier_3'],
        short=1,rates=(100,200,400),country_uses_bio_ships=True,has_federations_dlc=True)
    assert (m['len'],m['m1'],m['m2'])==(2,60,180)
    assert sample([mega],req,is_nomadic=True,has_federations_dlc=True)['count']==1
    for cards in ([],[ai]):
        r=Run(can_research_technology=cards,has_technology=[base],empire_size=100,
              flow_physics_research=100,flow_engineering_research=100,flow_society_research=100)
        r.m.update(ssw_plan_mode=1,ssw_plan_months=240)
        for page in (721,722,723):
            s=r.page(page)
            assert bool(s['rtfirst'])==bool(cards)
            if cards and page==721:assert '$tech_sapient_ai$' in r.text
            r.choose(page,'sst_close')
            assert r.m==dict(ssw_plan_mode=1,ssw_plan_months=240)
            runs+=1
    return runs
