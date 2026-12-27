"""Build-time selection of verified direct benefits. Country scope, read-only."""
def tt10_catalog():
    from shipdb import braces
    rows=[]
    sources={}
    for p in sorted((game/'common/technology').rglob('*.txt')):
        for m in re.finditer(r'(?ms)^(tech_\w+)\s*=\s*\{(.*?)^\}',db(p.relative_to(game/'common'))):
            sources[m[1]]=m[2]
    def value(body,field):
        raw=re.search(r'(?m)^\s*'+field+r'\s*=\s*([@\w.\-]+)',body)[1]
        return vanilla_nums.get(raw,raw)
    def sub(body,field):
        # Match only the direct block, never a nested modifier inside a swap.
        found=re.search(r'(?m)^\t'+field+r'\s*=\s*\{',body)
        return braces(body[found.start():],field) if found else ''
    def add(key,group,fields,zh,en,gate='',swap=''):
        key='tech_'+key
        body=sources[key]
        label=key
        if swap:
            sw=sub(body,'technology_swap')
            assert ' '.join(braces(sw,'trigger').split())==swap,(key,swap)
            label=value(sw,'name')
            gate+=' '+swap
            effect=braces(sw,'modifier')
        else:
            effect=sub(body,'modifier')
        stats=[]
        for field in fields.split():
            v=float(value(effect,field))
            stats.append(f'{v:+g}' if field.endswith('_add') else f'{100*v:+g}%')
        potential=' '.join(sub(body,'potential').split())
        potential=potential.replace('NOT = { has_ethic = ethic_gestalt_consciousness }','is_gestalt = no')
        potential=potential.replace('has_ethic = ethic_gestalt_consciousness','is_gestalt = yes')
        assert not potential or re.fullmatch(r'(?:(?:is_gestalt|is_nomadic|is_wilderness_empire|is_machine_empire|country_uses_bio_ships|has_federations_dlc) = (?:yes|no) *)+',potential),(key,potential)
        pre=sub(body,'prerequisites')
        assert not re.sub(r'[\s"]|tech_\w+','',pre),(key,pre)
        prereqs=tuple(re.findall(r'tech_\w+',pre))
        assert all(t in sources for t in prereqs)
        cost,weight=(float(value(body,f)) for f in ('cost','weight'))
        assert cost>0 and weight>0,(key,cost,weight)
        assert cost.is_integer()
        rows.append(dict(key=key,label=label,pre=prereqs,cost=cost,weight=weight,
            speed=float(value(effect,'all_technology_research_speed')) if group=='speed' else 0,
            area=value(body,'area'),group=group,gate=(potential+' '+gate).strip(),
            zh=zh.format(*stats),en=en.format(*stats)))
    for k in ('administrative_ai','sapient_ai','positronic_implants'):
        add(k,'speed','all_technology_research_speed planet_researchers_upkeep_mult',
            '全系研究速度 {}，科研岗位维护费 {}','Research speed {}, researcher upkeep {}')
    add('self_aware_logic','options','num_tech_alternatives_add','研究备选 {}','Research alternatives {}')
    for i in range(2,5):
        add('power_plant_'+str(i),'energy','planet_technician_energy_produces_mult',
            '技工岗位能量产出 {}','Technician energy {}')
    for i in range(1,6):
        add('space_science_'+str(i),'station','station_researchers_produces_mult',
            '研究站产出 {}','Research station output {}','is_nomadic = no')
    add('planetary_unification','unity','country_unity_produces_mult','凝聚力产出 {}','Unity production {}')
    for k in ('adaptive_bureaucracy','effective_bureaucracy'):
        add(k,'fund','country_edict_fund_add','法令经费 {}，仅在有相应开销时省凝聚力','Edict fund {}, savings depend on spending')
    add('colonial_centralization','leaders','country_official_cap_add country_commander_cap_add country_scientist_cap_add',
        '行政官 {}、指挥官 {}、科学家 {} 容量','Capacity for officials {}, commanders {}, scientists {}')
    for k in ('eco_simulation','gene_crops','nano_vitality_crops','nutrient_replication'):
        add(k,'food','planet_farmers_food_produces_mult','农夫岗位食物产出 {}','Farmer food {}')
    add('refit_standards','yard','starbase_shipyard_build_speed_mult ships_upkeep_mult',
        '船坞建造速度 {}，舰船维护费 {}','Shipyard speed {}, ship upkeep {}','is_beastmasters_empire = no')
    add('refit_standards','yard','starbase_shipyard_space_fauna_build_speed_mult space_fauna_ship_upkeep_mult',
        '太空兽群建造速度 {}，维护费 {}','Space fauna build speed {}, upkeep {}',swap='is_beastmasters_empire = yes')
    for k in ('mauler','weaver','harbinger','stinger'):
        add(k+'_build_speed','hull',f'ship_{k}_cost_mult shipsize_{k}_stage_1_build_speed_mult',
            '该生物舰型造价 {}，初阶建造速度 {}','This bio hull costs {}, stage 1 build speed {}')
    for i in range(1,5):
        add('doctrine_navy_size_'+str(i),'navy','country_naval_cap_add','海军容量 {}','Naval capacity {}')
    assert '"tech_mega_shipyard"' in db('megastructures/11_mega_shipyard.txt')
    add('mega_shipyard','mega','','解锁巨型船坞工程，建成前没有新增泊位','Unlocks the Mega Shipyard project. Build it to gain slots')
    for i in (1,2):
        add('advanced_metallurgy_'+str(i),'alloys','planet_metallurgists_produces_mult',
            '冶金岗位产出 {}','Metallurgist output {}')
    for i in range(1,4):
        add('mining_'+str(i),'minerals','planet_miners_minerals_produces_mult',
            '矿工岗位矿物产出 {}','Miner mineral output {}','is_nomadic = no')
    for k,t in zip(('corvette','destroyer','cruiser','battleship'),('small','medium','large','extra_large')):
        add(k+'_build_speed','hull',f'ship_{k}_cost_mult shipsize_{k}_build_speed_mult',
            '该舰型造价 {}，建造速度 {}','This hull costs {}, build speed {}','is_beastmasters_empire = no')
        add(k+'_build_speed','hull',f'{t}_space_fauna_ship_cost_mult {t}_space_fauna_build_speed_mult',
            '该体型太空兽群造价 {}，建造速度 {}','Fauna of this size cost {}, build speed {}',swap='is_beastmasters_empire = yes')
    for k in ('assembly_pattern','construction_templates'):
        add(k,'build','planet_building_build_speed_mult','行星建筑建造速度 {}','Planetary building speed {}')
    add('space_mining_1','minestations','station_gatherers_produces_mult','采矿站产出 {}','Mining station output {}','is_nomadic = no')
    return rows

tech10_rows=tt10_catalog()

def tech10_calc(with_staff=False):
    steps=[] if with_staff else staffing()
    steps.extend([mathv('tt'+k,0) for k in ('best','num','pickcount','prio','cost','runner','rprio','rcost','blocked','idle','long','late','gain','rgain')])
    steps.extend([mathv('ttmonths',-1),mathv('ttrmonths',-1),mathv('ttdays',-1),
        mathv('tthorizon',60),Cond('is_variable_set = sst_plan_months',mathv('tthorizon','sst_plan_months')),
        mathv('ttimpact',1,('+','modifier:empire_size_penalty_mult')),low('ttimpact'),
        mathv('tttech',1,('+','modifier:tech_cost_empire_size_mult')),low('tttech'),
        mathv('ttover','trigger:empire_size',('-',100)),low('ttover'),
        mathv('ttscale','sst_ttover',('*',.002),('*','sst_ttimpact'),('*','sst_tttech'),('+',1))])
    for i,k in enumerate(subjects09):
        a=str(i)
        steps.extend([mathv('ttn'+a,0),mathv('ttspeed'+a,1,('+','modifier:all_technology_research_speed'),
                ('+','modifier:country_'+k+'_tech_research_speed')),low('ttspeed'+a),
            mathv('ttflow'+a,'value:sst_flow_'+k+'_research'),low('ttflow'+a),
            mathv('ttmonthly'+a,'sst_ttflow'+a,('*','sst_ttspeed'+a))])
    # Higher class wins. Rank 1 is an optional fallback, 2+ addresses an identified goal.
    focus=lambda n:check('plan_mode','=',n)
    yard=check('short','>',0)
    gap=check('plan_gap','>',0)
    goals={'speed':[(focus(1),4)],'options':[(focus(1),3)],'station':[(focus(1),3)],
        'unity':[(focus(3),4)],'fund':[(focus(3),3)],
        'yard':[(focus(2),3),(yard,5)],'mega':[(focus(2),2),(yard,3)],
        'hull':[(focus(2),3),(yard,4)],'navy':[(focus(2),2)],'alloys':[(focus(2),3),(gap,5)]}
    for idx,resource in enumerate(('energy','food','minerals','alloys')):
        j=str(idx)
        steps.extend([mathv('ttnet'+j,'value:sst_flow_'+resource),mathv('ttdeadline'+j,6),
                      mathv('ttbill'+j,0)])
        if resource in charge:
            bill='sst_war'+charge[resource]
            steps.extend([Cond('is_variable_set = '+bill,mathv('ttbill'+j,bill)),
                mathv('ttafter'+j,'sst_ttnet'+j,('*',3),('-','sst_ttbill'+j))])
            goals.setdefault(resource,[]).append((check('ttbill'+j,'>',0)+' '+check('ttafter'+j,'<',0),5))
        # Reverse scan finds the last whole month before a negative settlement.
        # Ship replacement is paid at months 3 and 6, not continuously.
        for m in range(6,0,-1):
            steps.extend([mathv('ttneed','sst_ttbill'+j,('*',m//3)),
                mathv('ttremain','sst_ttnet'+j,('*',m),('+','value:sst_stock_'+resource),('-','sst_ttneed')),
                Cond(check('ttremain','<',0),mathv('ttdeadline'+j,m-1))])
        goals.setdefault(resource,[]).append((check('ttnet'+j,'<',0),3))
    for group in sorted({row['group'] for row in tech10_rows}):
        name='ttrank'+group
        steps.append(mathv(name,2 if group=='speed' else 1))
        for test,n in goals.get(group,[]):
            steps.append(Cond(test+' '+check(name,'<',n),mathv(name,n)))
    def better(prefix):
        p='tt'+prefix
        return 'OR = { '+check('ttscore','>','sst_'+p+'prio')+' AND = { '+check('ttscore','=','sst_'+p+'prio')+' '+check('tttime','<','sst_'+p+'months')+' } }'
    def place(key,prefix,best=False):
        p='tt'+prefix
        return block([mathv(target,'sst_tt'+source) for target,source in zip(
            ('tt'+key,p+'prio',p+'months',p+'cost'),('best','prio','months','cost') if best else ('index','score','time','points'))])
    update=Cond(better(''),place('runner','r',True)+' '+place('best',''),
                Cond(better('r'),place('runner','r')))
    jobs={'energy':0,'food':1,'minerals':2,'alloys':3}
    for index,row in enumerate(tech10_rows,1):
        area=subjects09.index(row['area'])
        key=row['key']
        condition=' '.join(['NOT = { has_technology = '+key+' }',row['gate'],
            *('has_technology = '+p for p in row['pre']),'can_research_technology = '+key])
        score='sst_ttrank'+row['group']
        work=[mathv('ttindex',index),mathv('ttscore',score)]
        if row['group'] in ('options','station'):
            work.append(Cond(check('plan_slow','=',area)+' '+check('ttscore','<',2),mathv('ttscore',2)))
        work.extend([mathv('ttpoints',int(row['cost']),('*','sst_ttscale')),
            mathv('tttime','sst_ttpoints',('/','sst_ttmonthly'+str(area)))])
        if row['group'] in jobs:
            j=str(jobs[row['group']])
            # The effect improves a job, not the entire economy. Check timing only.
            work.append(Cond(check('ttdeadline'+j,'<',6),Cond(
                check('tttime','<=','sst_ttdeadline'+j),mathv('ttscore',6),inc('ttlate',1))))
        work.extend([Cond(check('tttime','>','sst_tthorizon'),block([inc('ttlong',1),mathv('ttscore',1)])),
            Cond(check('ttscore','>=',2),inc('ttpickcount',1)),update])
        rank=Cond(check('ttmonthly'+str(area),'>',0),block(work),inc('ttblocked',1))
        if row['group'] in jobs:
            rank=Cond(check('staff'+str(jobs[row['group']]),'>',0),rank,inc('ttidle',1))
        steps.append(Cond(condition,block([inc('ttnum',1),inc('ttn'+str(area),1),rank])))
    steps.extend([Cond(check('ttbest','>',0),block([mathv('ttdays','sst_ttmonths',('*',30)),ceil('ttdays'),ceil('ttmonths'),rd('ttcost')])),
        Cond(check('ttrunner','>',0),block([ceil('ttrmonths'),rd('ttrcost')]))])
    for idx,row in enumerate(tech10_rows,1):
        if row['speed']:
            for field,p in (('best',''),('runner','r')):
                gain='tt'+p+'gain'
                steps.append(Cond(check('tt'+field,'=',idx),block([
                    mathv('ttproductive','sst_tthorizon',('-','sst_tt'+p+'months')),low('ttproductive'),
                    mathv(gain,'sst_ttflow0',('+','sst_ttflow1'),('+','sst_ttflow2'),
                          ('*',row['speed']),('*','sst_ttproductive')),rd(gain,1)])))
    return steps

def tt10_pages():
    opts=[B(631,L('sst_tech10','科技 · 当前首选','Technology shortlist')),
          B(632,L('sst_tech10_second','备选科技','Second choice')),
          B(633,L('sst_tech10_info','三系进度与排序依据','Research and ranking')),
          B(514,'sst_nav_514'),B(601,'sst_plan_home'),close]
    steps=plan10_inputs()+tech10_calc(with_staff=True)
    for offset,field,prefix in ((0,'best',''),(1,'runner','r')):
        title=('科技 · 当前首选','科技 · 第二选择')[offset]
        en=('Research priority','Research alternative')[offset]
        note='\\n\\n已核对前置与可研条件，未读取本轮抽卡。仅在研究界面出现时选取。'
        note_en='\\n\\nEligibility only. Pick it if offered. Current cards are unknown.'
        empty='没有可比较的'+('备选。' if offset else '项目。')+'请看三系进度，核对月产、岗位和前置。'
        desc=[(check('tt'+field,'=',0),empty+note,'No '+('second ' if offset else '')+'choice. Check output, jobs and prerequisites.'+note_en)]
        for index,row in enumerate(tech10_rows,1):
            a=subjects09.index(row['area'])
            name='§Y$'+row['label']+'$§!'
            info='[Root.sst_tt'+prefix
            prior='、'.join('$'+p+'$' for p in row['pre']) or '无'
            deps=', '.join('$'+p+'$' for p in row['pre']) or 'none'
            zh=tri09[a]+' · '+name+'\\n'+row['zh']+'\\n前置　'+prior+'\\n基础费用 '+str(int(row['cost']))+'，计入规模约 '+info+'cost]，从零约 '+info+'months] 个月。\\n优先级 '+info+'prio] / 6，初始权重 '+f"{row['weight']:g}"+'，不代表概率。'
            eng=subjects09[a].title()+' · '+name+'\\n'+row['en']+'\\nRequires '+deps+'\\nBase '+str(int(row['cost']))+', size adjusted ~'+info+'cost]. From zero ~'+info+'months] months.\\nPriority '+info+'prio]/6. Base weight '+f"{row['weight']:g}"+' before modifiers, not odds.'
            if row['speed']:
                zh+='\\n[Root.sst_tthorizon] 个月内三系合计约多 '+info+'gain] 科研点，未折算维护费。'
                eng+='\\n~'+info+'gain] extra points over [Root.sst_tthorizon] months across all fields, before upkeep.'
            desc.append((check('tt'+field,'=',index),zh+note,eng+note_en))
        cpage(631+offset,title,en,desc,steps,[v for i,v in enumerate(opts) if i!=offset])
    counts='[Root.sst_ttn0] / [Root.sst_ttn1] / [Root.sst_ttn2]'
    flow='[Root.sst_ttmonthly0] / [Root.sst_ttmonthly1] / [Root.sst_ttmonthly2]'
    cpage(633,'三系进度与排序依据','Research and ranking',(
        '物理 / 社会 / 工程\\n可研 '+counts+'，月进度 '+flow+'。\\n已核对的科技中可研 [Root.sst_ttnum]，匹配 [Root.sst_ttpickcount]。排除无在岗 [Root.sst_ttidle]、无进度 [Root.sst_ttblocked]。\\n超过 [Root.sst_tthorizon] 个月的 [Root.sst_ttlong] 项只作备选。计入季末补舰，赶不上半年内断供的增产科技 [Root.sst_ttlate] 项。\\n6 断供前增产，5 补舰缺口，4 核心目标或单舰型补强，3 目标相关或月亏，2 次要，1 备选。同级取用时短者。\\n按 1 倍费用、现有月产和研究速度估算。未计已有进度、细分类加速或抽卡修正。',
        'Physics / Society / Engineering\\nEligible '+counts+', points/mo '+flow+'.\\n[Root.sst_ttnum] eligible, [Root.sst_ttpickcount] relevant. Excluded [Root.sst_ttidle] unstaffed, [Root.sst_ttblocked] stalled.\\n[Root.sst_ttlong] beyond [Root.sst_tthorizon] months, fallback only. [Root.sst_ttlate] too late for shortages in 6 months including quarterly replacements.\\n6 before depletion, 5 fleet gap, 4 main goal or hull, 3 related goal or deficit, 2 supporting, 1 fallback. Faster wins ties.\\n1x cost, current rates, no stored progress, category bonuses or draw adjustments.'),
        steps+[rd('ttmonthly'+str(i),1) for i in range(3)],[v for i,v in enumerate(opts) if i!=2])
tt10_pages()
