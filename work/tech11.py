"""Bounded country research routes. All paths, row references and event IDs are one-based."""
def rt11_catalog():
    from shipdb import braces,field
    sources={}
    for f in sorted((game/'common/technology').rglob('*.txt')):
        for m in re.finditer(r'(?ms)^(tech_\w+)\s*=\s*\{(.*?)^\}',db(f.relative_to(game/'common'))):
            sources[m[1]]=m[2]
    rows=[dict(t,anypre=()) for t in tech10_rows]
    for key in ('destroyers','cruisers','battleships','harbingers','stingers','interstellar_fleet_traditions','mega_engineering'):
        key='tech_'+key
        body=sources[key]
        gate=' '.join(braces(body,'potential').split())
        assert gate in ('','country_uses_bio_ships = yes','country_uses_bio_ships = no'),key
        prereq=braces(body,'prerequisites')
        anypre=tuple(tuple(x.split()) for x in re.findall(r'OR\s*=\s*\{([^{}]*)\}',prereq))
        mandatory=re.sub(r'OR\s*=\s*\{[^{}]*\}','',prereq)
        assert not re.sub(r'[\s"]|tech_\w+','',mandatory),key
        pre=tuple(re.findall(r'tech_\w+',mandatory))
        assert all(k in sources for ks in (pre,*anypre) for k in ks),key
        def number(f):
            raw=field(body,f)
            return int(float(vanilla_nums.get(raw,raw)))
        if key=='tech_mega_engineering':
            assert anypre and 'megaengineering' in braces(body,'feature_flags')
            group='engineering'
            v=number('country_starbase_capacity_add')
            zh,en=f'恒星基地容量 +{v}，开启巨构研究',f'Starbase capacity +{v}, opens megastructure research'
        elif key=='tech_interstellar_fleet_traditions':
            group='fleet'
            assert key in next(t['pre'] for t in rows if t['group']=='yard')
            zh,en='通向船坞改装科技','Opens the refit technology route'
        else:
            group='frame'
            assert 'TECH_UNLOCK_' in body and 'CONSTRUCTION_TITLE' in body
            v=number('command_limit_add')
            zh,en=f'解锁舰型，舰队指挥上限 +{v}',f'Unlocks hull, fleet command limit +{v}'
        assert number('cost')>0 and number('weight')>0 and 'technology_swap' not in body,key
        rows.append(dict(key=key,label=key,pre=pre,anypre=anypre,cost=number('cost'),weight=number('weight'),
                         area=field(body,'area'),speed=0,group=group,gate=gate,zh=zh,en=en))
    paths=[(i,) for i in range(1,len(rows)+1)]
    for length in (2,3):
        for p in [p for p in paths if len(p)==length-1]:
            previous=rows[p[-1]-1]['key']
            for i,t in enumerate(rows,1):
                if not any(previous in ks for ks in (t['pre'],*t['anypre'])):continue
                q=(*p,i)
                gates=' '.join(rows[x-1]['gate'] for x in q)
                pairs=re.findall(r'(\w+) = (yes|no)',gates)
                if len(set(pairs))!=len(dict(pairs)):continue
                assert len({rows[x-1]['key'] for x in q})==length
                paths.append(q)
    return rows,paths
tech11_rows,tech11_paths=rt11_catalog()

def rt11_gate(path):
    owned=set()
    tests=[]
    jobs={'energy':0,'food':1,'minerals':2,'alloys':3}
    for step,i in enumerate(path):
        row=tech11_rows[i-1]
        k=row['key']
        tests.extend(['NOT = { has_technology = '+k+' }',row['gate']])
        tests.extend('has_technology = '+x for x in row['pre'] if x not in owned)
        for group in row['anypre']:
            if not owned.intersection(group):
                tests.append('OR = { '+' '.join('has_technology = '+x for x in group)+' }')
        if row['group'] in jobs:tests.append(check('staff'+str(jobs[row['group']]),'>',0))
        tests.append(check('ttmonthly'+str(subjects09.index(row['area'])),'>',0))
        if step==0:tests.extend(['can_research_technology = '+k,'NOT = { is_researching_technology = '+k+' }'])
        owned.add(k)
    return ' '.join(dict.fromkeys(t for t in tests if t))

def tech11_calc(branches=False):
    # joint11_inputs has already evaluated the shared economic ranks, workforces and rates.
    steps=[mathv('rt'+k,0) for k in ('best','months','first','count','far','gain','len','prio','hits','m1','m2','m3')]
    steps.append(mathv('rtraw','sst_ttflow0',('+','sst_ttflow1'),('+','sst_ttflow2')))
    if branches:steps+=routes13_init()
    military={'frame':3,'fleet':2,'yard':4,'hull':4,'navy':3,'mega':2}
    for group in sorted({row['group'] for row in tech11_rows}):
        v='rtrank'+group
        steps.append(mathv(v,1 if group in ('engineering','fleet','frame') else 'sst_ttrank'+group))
        if group in military:
            steps.append(Cond(check('jwar','=',1),low(v,military[group])))
            steps.append(Cond(check('plan_mode','=',2),low(v,3)))
        if group=='engineering':
            steps.append(Cond(check('short','>',0),low(v,2)))
        if group=='alloys':
            steps.append(Cond(check('plan_gap','>',0),low(v,5)))
    # Lexicographic, stable at exact ties. Only steps of the top relevant class earn hits.
    better=check('rtelapsed','<','sst_rtmonths')
    for x,y in (('rtn','rthits'),('rtpoints','rtgain'),('rttier','rtprio')):
        better='OR = { '+check(x,'>','sst_'+y)+' AND = { '+check(x,'=','sst_'+y)+' '+better+' } }'
    for idx,path in enumerate(tech11_paths,1):
        seq=[mathv('rt'+k,0) for k in ('elapsed','points','n','tier')]
        bonus=0.
        for j,i in enumerate(path,1):
            row=tech11_rows[i-1]
            a=str(subjects09.index(row['area']))
            seq.append(mathv('rtrate','sst_ttmonthly'+a))
            if bonus:seq.append(mathv('rtrate','sst_ttflow'+a,('*',round(bonus,6)),('+','sst_ttmonthly'+a)))
            seq.extend([mathv('rtspan',int(row['cost']),('*','sst_ttscale'),('/','sst_rtrate')),ceil('rtspan'),
                low('rtspan',1),inc('rtelapsed','sst_rtspan'),mathv('rtdate'+str(j),'sst_rtelapsed'),
                mathv('rtclass','sst_rtrank'+row['group']),
                Cond(check('rtclass','>','sst_rttier'),block([mathv('rttier','sst_rtclass'),mathv('rtn',0)])),
                Cond(check('rtclass','=','sst_rttier')+' '+check('rtclass','>',1),inc('rtn',1))])
            if row['speed']:
                seq.extend([mathv('rtleft','sst_plan_months',('-','sst_rtelapsed')),low('rtleft'),
                    mathv('rtadd','sst_rtleft',('*',row['speed']),('*','sst_rtraw')),inc('rtpoints','sst_rtadd')])
                bonus+=row['speed']
        choose=[mathv('rtbest',idx),mathv('rtfirst',path[0]),mathv('rtlen',len(path)),
                mathv('rtprio','sst_rttier'),mathv('rthits','sst_rtn'),mathv('rtmonths','sst_rtelapsed'),
                mathv('rtgain','sst_rtpoints')]
        choose.extend(mathv('rtm'+str(j),'sst_rtdate'+str(j) if j<=len(path) else 0) for j in (1,2,3))
        record=routes13_record(idx,path) if branches else []
        seq.append(Cond(check('rtelapsed','<=','sst_plan_months'),block([inc('rtcount',1),Cond(better,block(choose))]+record),inc('rtfar',1)))
        steps.append(Cond(rt11_gate(path),block(seq)))
    steps.append(rd('rtgain',1))
    return steps

def rt11_pages():
    steps=joint11_inputs()+tech11_calc()
    buttons=[nav(721,'科研路线','Research routes'),nav(722,'起点与前置','Entry requirements'),
             nav(723,'路线筛选与排序','Route ranking'),B(631,'sst_tech10'),B(701,'sst_joint_home'),close]
    empty=('没有可在计划期内完成的路线。检查起点、岗位与三系进度，或延长计划期。期外 [Root.sst_rtfar] 条。',
           'No eligible route fits the horizon. Check the first step, staffing or output. Beyond horizon [Root.sst_rtfar].')
    routes=[(check('rtbest','=',0),*empty)]
    entry=[(check('rtfirst','=',0),*empty)]
    for idx,path in enumerate(tech11_paths,1):
        zh=[]; en=[]
        for j,i in enumerate(path,1):
            t=tech11_rows[i-1]
            a=subjects09.index(t['area'])
            date='[Root.sst_rtm'+str(j)+']'
            title='§Y$'+t['label']+'$§!'
            zh.append('第 '+date+' 月 · '+tri09[a]+' · '+title+'\\n'+t['zh'])
            en.append('Month '+date+' · '+t['area'].title()+' · '+title+'\\n'+t['en'])
        tail='\\n\\n期限内 [Root.sst_rtcount] 条，预计提速额外贡献 [Root.sst_rtgain] 科研点。\\n首项须在卡面确认。后续假定满足层级且依次抽到，未计等卡时间。'
        tail_en='\\n\\n[Root.sst_rtcount] routes fit. Speed bonus ~[Root.sst_rtgain] points.\\nConfirm the first card. Later draws and tiers are conditional. No wait included.'
        routes.append((check('rtbest','=',idx),'\\n'.join(zh)+tail,'\\n'.join(en)+tail_en))
    for i,t in enumerate(tech11_rows,1):
        title='§Y$'+t['label']+'$§!'
        def deps(join,alt):
            names=['$'+x+'$' for x in t['pre']]+['('+alt.join('$'+x+'$' for x in g)+')' for g in t['anypre']]
            return join.join(names)
        cost=str(int(t['cost']))
        entry.append((check('rtfirst','=',i),
            title+'\\n已核对的前置　'+(deps('、',' 或 ') or '无')+'\\n基础费用 '+cost+'，预计第 [Root.sst_rtm1] 月完成。\\n'+t['zh']+'\\n\\n未读取当前抽卡。实际费用和可选项以研究界面为准。每步完成后重新推演。',
            title+'\\nChecked prerequisites '+(deps(', ',' or ') or 'none')+'\\nBase cost '+cost+', completion in month [Root.sst_rtm1].\\n'+t['en']+'\\n\\nCurrent cards unknown. Check actual prices and offers. Recalculate after each step.'))
    cpage(721,'科研 · 建议路线','Suggested route',routes,steps,buttons[1:])
    cpage(722,'科研 · 先做哪项','First research choice',entry,steps,[buttons[0],*buttons[2:]])
    cpage(723,'科研 · 比较依据','Route ranking',(
        '计划 [Root.sst_plan_months] 个月，可完成 [Root.sst_rtcount] 条，期外 [Root.sst_rtfar] 条。\\n按最高优先级 [Root.sst_rtprio]、额外科研点、同级重点项数 [Root.sst_rthits]、较短用时依次比较。战争时提高船坞和舰型优先级。\\n最多三步，按当前三系进度和规模逐步串行估算。提速仅计完成后剩余整月。未计已有进度、分类加成和维护费。',
        'Horizon [Root.sst_plan_months] months. [Root.sst_rtcount] fit, [Root.sst_rtfar] beyond.\\nCompare highest priority [Root.sst_rtprio], extra research points, matching priority steps [Root.sst_rthits], then shorter time. War favors yards and hulls.\\nUp to three sequential steps at current rates and size. Speed counts in remaining whole months. Excludes progress, category bonuses and upkeep.'),
        steps,[*buttons[:2],*buttons[3:]])
rt11_pages()
