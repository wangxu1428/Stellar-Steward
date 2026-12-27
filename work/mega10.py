"""Country-scope marginal investment screen. Compile reviewed vanilla transitions only."""
from shipdb import field as _mgfield, braces as _mgbraces, constants as _mgconstants, var as _mgvars

# An id denotes a destination stage, not an asset identifier. Never credit old output twice.
_mgres=('energy','minerals','alloys','food','unity','trade')
_mgscience=('physics_research','society_research','engineering_research')

def _mgdata():
    result={}
    for file,base,num,lo,hi,repair in (
        ('01_dyson_sphere','dyson_sphere',0,1,5,'ruined'),
        ('06_matter_decompressor','matter_decompressor',10,1,4,'ruined'),
        ('03_think_tank','think_tank',20,1,3,'ruined'),
        ('17_orbital_arc_furnace','orbital_arc_furnace',30,2,4,'destroyed'),
        ('18_dyson_swarm','dyson_swarm',40,2,3,None)):
        src=db('megastructures/'+file+'.txt')
        constants=_mgvars|_mgconstants(src)
        def number(body,key,default='0'):
            x=_mgfield(body,key,default)
            return float(constants.get(x,x))
        def flow(body,kind,k):
            return number(_mgbraces(_mgbraces(body,'resources'),kind),k)
        def costs(body,bio):
            out=dict.fromkeys(_mgres,0)
            resources=_mgbraces(body,'resources')
            for m in re.finditer(r'\bcost\s*=\s*\{',resources):
                # Both unconditional blocks AND the applicable ship-type blocks are charged.
                c=_mgbraces(resources[m.start():],'cost')
                trig=compact(_mgbraces(c,'trigger'))
                if trig:
                    assert trig in ('country_uses_bio_ships = yes','country_uses_bio_ships = no'),trig
                    if trig.endswith('yes')!=bio:continue
                assert set(re.findall(r'\b(\w+)\s*=',c))<=set(_mgres)|{'country_uses_bio_ships','trigger','mult'},c
                for k in _mgres:out[k]+=number(c,k)*number(c,'mult','1')
            assert out['alloys']>0 and out['unity']>0 and not any(out[x] for x in ('energy','minerals','trade')),out
            assert all(int(x)==x>=0 for x in out.values()),out
            return tuple(int(out[x]) for x in ('alloys','food','unity'))
        for step in range(lo,hi+1+bool(repair)):
            old=base+'_'+(repair if step>hi else str(step-1))
            new=base+'_'+('restored' if step>hi else str(step))
            a,b=bracket(src,old),bracket(src,new)
            assert a and b and old in _mgbraces(b,'upgrade_from').split(),new
            tech=re.findall(r'\btech_\w+',_mgbraces(b,'prerequisites') or _mgbraces(b,'possible'))
            days=int(number(b,'build_time'))
            assert len(tech)==1 and days>0 and days%30==0,(new,tech,days)
            def change(kind,k):return flow(b,kind,k)-flow(a,kind,k)
            upkeep={k:change('upkeep',k) for k in _mgres+_mgscience}
            delta={k:change('produces',k)-upkeep[k] for k in _mgres+_mgscience}
            assert {k for k in upkeep if upkeep[k]}<={'energy','alloys'}
            assert len({delta[k] for k in _mgscience})==1 and not any(delta[k] for k in ('food','unity','trade'))
            speed=100*(number(_mgbraces(b,'country_modifier'),'all_technology_research_speed')-
                       number(_mgbraces(a,'country_modifier'),'all_technology_research_speed'))
            result[num+step]=dict(old=old,new=new,tech=tech[0],days=days,normal=costs(b,False),
                                  bio=costs(b,True),delta=delta,upkeep=upkeep,speed=round(speed,5))
    return result

_mgdb=_mgdata()

def _mgscan(ids):
    # Test empire policy once. In the iterator root remains the evaluating country.
    ids=list(ids)
    v=[mathv('mg'+k,0) for k in ('busy','locked','short','count','site')]
    v+=[mathv('mgstock'+k,'value:sst_stock_'+k) for k in ('alloys','food','unity')]
    v+=[mathv('mgreserve','sst_plan_gap',('*',6)),low('mgreserve'),sub('mgstockalloys','sst_mgreserve')]
    # Snapshot current modifiers. Expiring bonuses may move the actual completion date.
    v+=[mathv('mgrate',1,('+','modifier:megastructure_build_speed_mult')),
        mathv('mgcostmult',1,('+','modifier:megastructures_cost_mult')),
        mathv('mgunitymult','sst_mgcostmult',('+','modifier:megastructures_unity_cost_mult')),
        mathv('mgmaint',1,('+','modifier:megastructures_upkeep_mult')),low('mgmaint')]
    if 1 in ids:
        v.append(Cond('has_policy_flag = interference_aggressive',mathv('mgopen',1),mathv('mgopen',0)))
    branches=[]
    for i in ids:
        k='mgidle'+str(i)
        v.append(mathv(k,0))
        accept='root = { '+inc(k,1)+' }'
        if i<10:
            occupied='OR = { is_colony = yes sapient_pop_amount > 0 }' if i==2 else 'is_colony = yes'
            holy='any_system_planet = { has_modifier = consecrated_world is_frozen_by_dyson_sphere = yes }' if i in (5,6) else ''
            site=('system_has_arc_furnace = no solar_system = { NOR = { has_star_flag = arc_furnace_construction '
                  'any_system_planet = { '+occupied+' is_artificial = no exists = owner owner = { is_primitive = no } } '
                  +holy+' } }')
            preftl='solar_system = { any_system_planet = { exists = owner owner = { is_primitive = yes } } }'
            reject='root = { '+inc('mgsite',1)+' }'
            allowed=Cond(preftl,'root = { '+Cond(check('mgopen','=',1),inc(k,1),inc('mgsite',1))+' }',accept)
            accept=Cond(site,allowed,reject)
        branches.append(Cond('is_megastructure_type = '+_mgdb[i]['old'],
                             Cond('is_upgrading = no',accept,'root = { '+inc('mgbusy',1)+' }')))
    return v+['every_owned_megastructure = {\n'+block(branches)+'\n}']

def _mgcost(i,action):
    d=_mgdb[i]
    gate='has_technology = '+d['tech']+' '+' '.join(check(k,'>',0) for k in ('mgrate','mgcostmult','mgunitymult'))
    if i==2:
        gate+=' NOT = { has_country_flag = built_dyson_sphere_contingency_swarm } OR = { has_relic = r_contingency_core NOT = { has_country_flag = built_dyson_sphere_swarm } }'
    def cost(vals):
        return block([mathv('mgc'+k,n,('*','sst_mgunitymult' if k=='unity' else 'sst_mgcostmult'))+ ' '+ceil('mgc'+k)
                      for k,n in zip(('alloys','food','unity'),vals)])
    have=' '.join(check('mgstock'+k,'>=','sst_mgc'+k) for k in ('alloys','food','unity'))
    price=[mathv('mgprice','sst_mgcalloys',('*','sst_plan_price_alloys'),('+','sst_mgcunity')),
           mathv('mgfoodprice','sst_mgcfood',('*','sst_plan_price_food')),inc('mgprice','sst_mgfoodprice')]
    # Count full operating months only, including when construction ends mid-month.
    months=[mathv('mgbuild',d['days'],('/','sst_mgrate')),ceil('mgbuild'),
            mathv('mgdelay','sst_mgbuild',('/',30)),ceil('mgdelay'),
            mathv('mgactive','sst_plan_months',('-','sst_mgdelay')),low('mgactive')]
    num='sst_mgidle'+str(i)
    apply=[Cond('country_uses_bio_ships = yes',cost(d['bio']),cost(d['normal'])),
           Cond(have,block([inc('mgcount',num)]+price+months+action),inc('mgshort',num))]
    return Cond(check('mgidle'+str(i),'>',0),Cond(gate,block(apply),inc('mglocked',num)))

def _mgflow(i):
    delta,upkeep=_mgdb[i]['delta'],_mgdb[i]['upkeep']
    result=[mathv('mgflow',0)]
    for k in ('energy','minerals','alloys'):
        if delta[k] or upkeep[k]:
            result+=[mathv('mgterm',-int(upkeep[k]),('*','sst_mgmaint'),('+',int(delta[k]+upkeep[k])),
                            ('*','sst_plan_price_'+k)),inc('mgflow','sst_mgterm')]
    return result

def _mgdetails():
    return [mathv('mgdays','sst_mgbuild'),mathv('mgmonths','sst_mgactive')]+[
        mathv('mg'+k,'sst_mgc'+k) for k in ('alloys','food','unity')]

def mega10_calc():
    ids=tuple(i for i in _mgdb if i<20)
    v=_mgscan(ids)+[mathv('mg'+k,0) for k in _mgres+('best','value','days','months','top','topset','monthly','payback')]
    for i in ids:
        save=_mgdetails()+[mathv('mgbest',i),mathv('mgvalue','sst_mgnet'),mathv('mgmonthly','sst_mgflow'),
                            mathv('mgpayback','sst_mgprice',('/','sst_mgflow')),ceil('mgpayback'),
                            inc('mgpayback','sst_mgdelay')]
        # Keep the best non-positive estimate visible to the player, never as a funded action.
        v.append(_mgcost(i,_mgflow(i)+[
            mathv('mgnet','sst_mgactive',('*','sst_mgflow'),('-','sst_mgprice')),
            Cond('OR = { '+check('mgtopset','=',0)+' '+check('mgnet','>','sst_mgtop')+' }',
                 block([mathv('mgtopset',1),mathv('mgtop','sst_mgnet')])),
            Cond(check('mgnet','>','sst_mgvalue'),block(save))]))
    return v

def _mgnexus():
    ids=(21,22,23,24)
    v=_mgscan(ids)+[mathv('mg'+k,0) for k in ('research','speed','points','upkeep','best')]
    for i in ids:
        d=_mgdb[i]
        points=int(d['delta']['physics_research'])
        # Within one family compare only raw research, never sell research for a made-up price.
        save=_mgdetails()+[mathv('mgbest',i),mathv('mgpoints','sst_mgtest'),mathv('mgresearch',points),
              mathv('mgspeed',int(d['speed'])),mathv('mgupkeep',int(d['upkeep']['energy']),('*','sst_mgmaint'))]
        v.append(_mgcost(i,[mathv('mgtest','sst_mgactive',('*',points)),
                            Cond(check('mgtest','>','sst_mgpoints'),block(save))]))
    return v

def _mghurdles():
    ids=(32,33,34,35,42,43)
    v=_mgscan(ids)
    for i in ids:
        key='mgbreak'+str(i)
        # Gross extra monthly output needed, including the increase in ongoing upkeep.
        v+=[mathv(key,0),_mgcost(i,_mgflow(i)+[Cond(check('mgactive','>',0),
            block([mathv(key,'sst_mgprice',('/','sst_mgactive'),('-','sst_mgflow')),ceil(key)]))])]
    return v

def mega10_pages():
    fixed=nav(641,'巨构投资 · 边际回报','Megastructure returns')
    nexus=nav(642,'科学枢纽 · 科研增量','Science Nexus')
    site=nav(643,'电弧熔炉和戴森云 · 回本线','Arc Furnace and Dyson Swarm')
    back_plan=B(601,'sst_plan_home')
    counts=('\\n\\n可估 [Root.sst_mgcount]　升级中 [Root.sst_mgbusy]　科技或资格限制 [Root.sst_mglocked]　库存不足 [Root.sst_mgshort]。',
            '\\n\\nEligible [Root.sst_mgcount] · Upgrading [Root.sst_mgbusy] · Locked [Root.sst_mglocked] · Short [Root.sst_mgshort].')
    cost=('\\n需合金 [Root.sst_mgalloys]、食物 [Root.sst_mgfood]、凝聚力 [Root.sst_mgunity]。工期 [Root.sst_mgdays] 天，窗内投产 [Root.sst_mgmonths] 月。',
          '\\nAlloys [Root.sst_mgalloys], food [Root.sst_mgfood], unity [Root.sst_mgunity]. [Root.sst_mgdays] days to build, [Root.sst_mgmonths] months online.')
    head=('按当前买价与修正估算，1 凝聚力暂按 1 贸易。预留六个月合金缺口 [Root.sst_mgreserve]。只算已有设施的下一步。工期、造价和资格以游戏为准。',
          'Current buy prices and modifiers. Unity valued at 1 trade. Six months of alloy shortfall reserved ([Root.sst_mgreserve]). Existing sites only. Check costs, time and eligibility.')
    def rows(choices,detail,tail):
        return match_group([(cond,cn+detail[0]*show+counts[0]+tail[0],en+detail[1]*show+counts[1]+tail[1])
                            for cond,cn,en,show in choices])
    choices=[(check('mgbest','=',6),'修复戴森球','Restore Dyson Sphere',1),
             (check('mgbest','=',15),'修复物质解压器','Restore Matter Decompressor',1),
             (check('mgbest','>=',11),'物质解压器 → 第 [Root.sst_mgstage] 阶段','Matter Decompressor → stage [Root.sst_mgstage]',1),
             (check('mgbest','>',0),'戴森球 → 第 [Root.sst_mgstage] 阶段','Dyson Sphere → stage [Root.sst_mgstage]',1),
             (check('mgcount','>',0),'窗内无法回本。最优净值 [Root.sst_mgtop] 贸易。','No payback in this window. Best net [Root.sst_mgtop] trade.',0),
             ('always = yes','暂无可评估的戴森球或物质解压器。','No eligible Dyson Sphere or Matter Decompressor.',0)]
    detail=('\\n投产后每月净增 [Root.sst_mgmonthly] 贸易等值，含工期约 [Root.sst_mgpayback] 个月回本。[Root.sst_plan_months] 个月净值 [Root.sst_mgvalue]。'+cost[0],
            '\\nExtra [Root.sst_mgmonthly] trade/month. Payback in [Root.sst_mgpayback] months including construction. Net [Root.sst_mgvalue] over [Root.sst_plan_months] months.'+cost[1])
    tail=('星系受限 [Root.sst_mgsite]。\\n'+head[0],' System blocked [Root.sst_mgsite].\\n'+head[1])
    cpage(641,'巨构投资 · 固定产出','Megastructures · fixed output',rows(choices,detail,tail),
          plan10_inputs()+mega10_calc()+[mathv('mgstage','sst_mgbest'),Cond(check('mgstage','>',10),sub('mgstage',10))],
          [nexus,site,B(305,'sst_nav_305'),back_plan,close])
    choices=[(check('mgbest','=',24),'修复科学枢纽','Restore Science Nexus',1),
             (check('mgbest','>',0),'科学枢纽 → 第 [Root.sst_mgstage] 阶段','Science Nexus → stage [Root.sst_mgstage]',1),
             (check('mgcount','>',0),'本期内无新增科研产出，可延长评估期。','No new research in this window. Try a longer horizon.',0),
             ('always = yes','暂无可评估的科学枢纽。','No eligible Science Nexus.',0)]
    detail=('\\n三科各增加 [Root.sst_mgresearch] / 月，窗内各增 [Root.sst_mgpoints]。另加研究速度 [Root.sst_mgspeed] 个百分点，月增维护 [Root.sst_mgupkeep] 能量。'+cost[0],
            '\\nEach field gains [Root.sst_mgresearch]/month, [Root.sst_mgpoints] in this window. Research speed +[Root.sst_mgspeed] percentage points. Extra upkeep [Root.sst_mgupkeep] energy/month.'+cost[1])
    tail=('\\n按各科新增基础点数比较，速度另列。预留六个月合金缺口。开工前请复核实际费用和工期。',
          '\\nRanked by base points per field. Speed shown separately. Six months of alloy shortfall reserved. Check in-game costs and times.')
    cpage(642,'科学枢纽 · 新增产出','Science Nexus · incremental output',rows(choices,detail,tail),
          plan10_inputs()+_mgnexus()+[mathv('mgstage','sst_mgbest',('-',20))],[fixed,site,back_plan,close])
    cpage(643,'星系产出 · 回本线','Local output · break-even',(
          '[Root.sst_plan_months] 个月内回本，投产后每月须额外产出多少贸易等值？已计新增维护。\\n熔炉 1→2　[Root.sst_mgbreak32]　2→3　[Root.sst_mgbreak33]　3→4　[Root.sst_mgbreak34]　修复　[Root.sst_mgbreak35]\\n戴森云 1→2　[Root.sst_mgbreak42]　2→3　[Root.sst_mgbreak43]\\n0 表示无合格项目或期内无法投产。矿藏和恒星产出因地而异，未纳入收益排名。'
          +counts[0]+'\\n'+head[0],
          'Gross extra trade/month needed after completion to break even over [Root.sst_plan_months] months, including extra upkeep.\\nArc Furnace 1→2 [Root.sst_mgbreak32] · 2→3 [Root.sst_mgbreak33] · 3→4 [Root.sst_mgbreak34] · Restore [Root.sst_mgbreak35]\\nDyson Swarm 1→2 [Root.sst_mgbreak42] · 2→3 [Root.sst_mgbreak43]\\n0 means unavailable. Site-dependent output is unranked.'
          +counts[1]+'\\n'+head[1]),plan10_inputs()+_mghurdles(),[fixed,nexus,back_plan,close])
