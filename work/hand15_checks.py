"""Compare country script results with independent hand filtering/ranking."""
def verify_hand15():
    import random
    from modsim import Run,ev,flatten
    from modbuild import hand15_keys,hand15_swaps,hand15_class,hand15_base,tech12_rows,_HA
    assert len(hand15_keys)==683 and len(hand15_swaps)==11
    assert tuple(sorted(set(hand15_keys)))==hand15_keys
    assert all(k not in ('give_technology','set_research','add_research_option','add_resource')
               for page in range(1401,1408) for k,op,v in flatten(ev[page]))
    ids={name:i+1 for i,name in enumerate(hand15_keys)}
    n=0
    def trial(cards,mode=0,bio=False,war=False,known=(),studying=(),extra=(),low=''):
        nonlocal n
        r=Run(has_tech_option=cards,has_technology=known,is_researching_technology=studying,
              can_research_technology=extra,country_uses_bio_ships=bio,is_at_war=war)
        if low:r.d.update({'flow_'+low:-5,'stock_'+low:1})
        prefs=dict(ssw_plan_mode=mode,ssw_skip15_farming=1,ssw_focus15=1)
        r.m.update(prefs)
        y=r.page(1401)
        for j,area in enumerate(_HA):
            order=[]
            for k in cards:
                i=ids[k]-1
                row=tech12_rows[i]
                if k in studying or (k in known and not row['flags']&2):continue
                if (hand15_swaps.get(k,row['area']) if bio else row['area'])!=area:continue
                role=hand15_class(k)
                bonus=0
                if role in ('fleet','alloys'):bonus+=28*(mode==2)+16*war
                if role=='food' and bio:bonus+=10
                if role=='research' and mode==1 or role=='unity' and mode==3:bonus+=30
                if low and role==('goods' if low=='consumer_goods' else low):bonus+=55
                order.append((hand15_base(i)+bonus,i+1))
            order.sort(key=lambda pair:(-pair[0],pair[1]))
            prefix='hc'+area[0]
            assert y[prefix+'count']==len(order)
            (first,a),(second,b)=(order+[(0,0),(0,0)])[:2]
            assert [y[prefix+k] for k in ('id','score','alt','next')]==[a,first,b,second],(j,cards)
            if n<6:
                for page,idx in [(1402+j,a),(1405+j,b)]:
                    r.page(page)
                    if idx:assert '$'+hand15_keys[idx-1]+'$' in r.text
                    if page==1402+j:
                        from modsim import get,allv
                        visible=[get(o,'name') for o in allv(ev[page],'option') if r.test(get(o,'trigger',[]))]
                        assert ('sst_cardtie_'+str(j) in visible)==bool(b and second==first)
                        assert ('sst_nav_'+str(1405+j) in visible)==bool(b and second<first)
                    r.choose(page,'sst_close')
                    assert r.m==prefs
        r.choose(1401,'sst_close')
        assert r.m==prefs
        n+=1
        return y
    trial([],extra=hand15_keys)
    trial(['tech_physics_1','tech_space_science_1','tech_lasers_2','tech_ground_defense_planning','tech_doctrine_navy_size_1'])
    pair=['tech_lasers_2','tech_physics_1']
    assert trial(pair,mode=1)['hcpid']==ids[pair[1]]
    assert trial(pair,mode=2)['hcpid']==ids[pair[0]]
    assert trial(pair,mode=2,studying=pair[:1])['hcpid']==ids[pair[1]]
    assert trial(pair,known=pair)['hcpid']==0
    assert trial(['tech_strike_craft_1'],bio=True)['hcsid']==ids['tech_strike_craft_1']
    assert trial(['tech_lasers_2','tech_power_plant_2'],mode=2,low='energy')['hcpid']==ids['tech_power_plant_2']
    assert trial(['tech_strike_craft_1'])['hceid']==ids['tech_strike_craft_1']
    rng=random.Random(46215)
    for bio in [False,True]:
        for mode in range(4):
            trial(hand15_keys,mode,bio)
            for j in range(10):
                hand=rng.sample(hand15_keys,16)
                trial(hand,mode,bio,bool(j%2),hand[:3],hand[3:6],hand15_keys)
    return n
