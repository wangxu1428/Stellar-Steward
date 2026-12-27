"""Finite weighted research draws. Scenario estimates, not the game's card hand."""

def dr13_catalog():
    definitions=db('defines/00_defines.txt')
    def define(key):
        return float(re.search(r'(?m)^\s*'+key+r'\s*=\s*([\d.]+)',definitions)[1])
    base,previous=int(define('NUM_TECH_ALTERNATIVES')),define('TECH_WEIGHT_PREVIOUS_OPTION')
    assert base>0 and 0<previous<=1
    source={}
    for f in (game/'common/technology').glob('*.txt'):
        source.update(dt12_fields(db(f.relative_to(game/'common')))[1])
    rows=[]
    def simple(raw):
        # The engine's researchability trigger is still required for every row.
        raw=' '.join(raw.replace('"','').split())
        raw={'host_has_dlc = Apocalypse':'has_apocalypse_dlc = yes',
             'host_has_dlc = Federations':'has_federations_dlc = yes',
             'has_ethic = ethic_gestalt_consciousness':'is_gestalt = yes',
             'NOT = { has_ethic = ethic_gestalt_consciousness }':'is_gestalt = no',
             'num_owned_planets < 2':check('drworlds','<',2)}.get(raw,raw)
        if raw==check('drworlds','<',2):return raw
        atom=r'(?:(?:is_\w+|has_\w+|country_uses_\w+) = (?:yes|no)|(?:has_technology|has_policy_flag|has_country_flag|has_ascension_perk|has_ethic|has_origin|is_country_type|has_civic|has_tradition|has_crisis_level) = \w+)'
        if re.fullmatch(r'(?:'+atom+r' *)+',raw) or re.fullmatch(r'(?:OR|NOR|NOT|AND) = \{ (?:'+atom+r' )+\}',raw):return raw
        return ''
    for i,t in enumerate(tech12_rows):
        k=t['key']
        _,body=dt12_fields(source[k][0])
        wm,mods=dt12_fields('\n'.join(body.get('weight_modifier',[])))
        raw=wm.get('factor','1')
        weight=t['weight']*float(vanilla_nums.get(raw,raw)) if t['weight']>=0 else -1
        assert weight<0 or (weight==0)==bool(t['flags']&4)
        # Read conditional zero factors only if their entire trigger can be represented.
        zeros=[]
        for v in mods.get('modifier',[]):
            hit=re.search(r'\bfactor\s*=\s*0(?:\.0+)?(?=[\s}]|$)',v)
            if hit:
                gate=simple(v[:hit.start()]+v[hit.end():])
                if gate:zeros.append(gate)
        gates=[simple(t['gate'])]
        if not t['flags']&2:gates.append('NOT = { has_technology = '+k+' }')
        gates.extend('has_technology = '+x for x in t['pre'])
        for group in t['anypre']:gates.append('OR = { '+' '.join('has_technology = '+x for x in group)+' }')
        gates.append('can_research_technology = '+k)
        shift=False
        for swap in body.get('technology_swap',[]):
            fields,blocks=dt12_fields(swap)
            if fields.get('area',t['area'])!=t['area']:
                assert t['area']=='engineering' and fields['area']=='society'
                assert ' '.join(blocks['trigger'][0].split())=='country_uses_bio_ships = yes'
                shift=True
        rows.append(dict(id=i+1,key=k,area=subjects09.index(t['area']),weight=weight,shift=shift,
                         gate=' '.join(x for x in gates if x),zeros=tuple(zeros),
                         uncertain=bool(t['flags']&(16|32)) or bool(t['gate'] and not simple(t['gate']))))
    return base,previous,rows
draw13_base,draw13_previous,draw13_rows=dr13_catalog()
dr13_short={dt12_index[t['key']]+1 for t in tech11_rows}
dr13_deep={i+1 for i in dt12_use}
dr13_cap=12

def dr13_pool():
    from collections import defaultdict
    # Build once per touched subject; never re-scan the catalog for every card.
    pool=[defaultdict(list) for _ in range(3)]
    for t in draw13_rows:
        if t['shift']:
            pool[1][t['weight']].append((t,'country_uses_bio_ships = yes '))
            pool[2][t['weight']].append((t,'country_uses_bio_ships = no '))
        else:pool[t['area']][t['weight']].append((t,''))
    steps=[mathv('drworlds','trigger:num_owned_planets'),mathv('drslots',draw13_base,('+','modifier:num_tech_alternatives_add')),floor('drslots'),low('drslots')]
    def area(t,p):
        out=[mathv(p+'key',t['id']),mathv(p+'area',t['area'])]
        if t['shift']:out.append(Cond('country_uses_bio_ships = yes',mathv(p+'area',1)))
        return block(out)
    for p in ('drs','drd'):
        steps.extend([mathv(p+'key',0),mathv(p+'area',-1),mathv(p+'w',0)])
    for i,r in enumerate(tech11_rows,1):
        steps.append(Cond(check('rtfirst','=',i),area(draw13_rows[dt12_index[r['key']]],'drs')))
    for i in sorted(dr13_deep):
        steps.append(Cond(check('dtnext','=',i),area(draw13_rows[i-1],'drd')))
    for a,groups in enumerate(pool):
        lines=[mathv('dr'+k,0) for k in ('n','min','max','second','sum','zero','unknown','unc')]
        for w,bucket in sorted(groups.items()):
            if w>0:lines.append(mathv('drhit',0))
            for t,extra in bucket:
                if w<=0:act=inc('drzero' if w==0 else 'drunknown',1)
                else:
                    add=[inc('drhit',1)]
                    if t['uncertain']:add.append(inc('drunc',1))
                    for p,targets in (('drs',dr13_short),('drd',dr13_deep)):
                        if t['id'] in targets:add.append(Cond(check(p+'key','=',t['id']),mathv(p+'w',w)))
                    act=block(add)
                    if t['zeros']:
                        gate='OR = { '+' '.join('AND = { '+v+' }' for v in t['zeros'])+' }'
                        act=Cond(gate,inc('drzero',1),act)
                lines.append(Cond(extra+t['gate'],act))
            if w>0:
                lines.append(Cond(check('drhit','>',0),block([
                    Cond(check('drn','=',0),mathv('drmin',w)),
                    Cond(check('drhit','>',1),mathv('drsecond',w),mathv('drsecond','sst_drmax')),
                    mathv('drmax',w),
                    inc('drn','sst_drhit'),mathv('drgroup','sst_drhit',('*',w)),inc('drsum','sst_drgroup')])))
        for p in ('drs','drd'):
            lines.append(Cond(check(p+'area','=',a),block([mathv(p+k,'sst_dr'+k) for k in ('n','min','max','second','sum','zero','unknown','unc')])))
        steps.append(Cond('OR = { '+check('drsarea','=',a)+' '+check('drdarea','=',a)+' }',block(lines)))
    return steps

def dr13_probability(p):
    # Conditional miss probabilities. After j misses, removed mass lies between
    # j*min and j*max. The heaviest rival is explicit; only the tail is averaged.
    def v(k):return 'sst_'+p+k
    def hazard(k,den,w):
        return block([mathv('drchance',w,('*',100),('/',den)),
                      mathv('drremain',100,('-','sst_drchance')),low('drremain'),
                      mathv(p+k,v(k),('*','sst_drremain'),('/',100))])
    def transition(tag,w):
        # A = missed with heavy still available, B = missed after drawing heavy.
        # Use old A in the transfer. Zero tail mass also handles a two-card pool.
        a,b='dra'+tag,'drb'+tag
        return block([mathv('drda',w,('+','sst_drheavy'),('+','sst_drx')),
            mathv('drdb',w,('+','sst_dry')),
            mathv('drmove','sst_'+a,('*','sst_drheavy'),('/','sst_drda')),
            mathv(b,'sst_'+b,('*','sst_dry'),('/','sst_drdb'),('+','sst_drmove')),
            mathv(a,'sst_'+a,('*','sst_drx'),('/','sst_drda'))])
    full=[mathv(p+k,100) for k in ('prob','lo','hi','prev','multi')]+[mathv(p+'wait',1),mathv(p+'valid',1)]
    estimate=[mathv(p+k,100) for k in ('prob','lo','hi','prev')]
    estimate.extend([mathv('drrivals',v('n'),('-',1)),mathv('drtail','sst_drrivals',('-',1)),
        Cond(check(p+'w','=',v('max')),mathv('drheavy',v('second')),mathv('drheavy',v('max'))),
        mathv('dravg',0),Cond(check('drtail','>',0),
            mathv('dravg',v('sum'),('-',v('w')),('-','sst_drheavy'),('/','sst_drtail'))),
        mathv('drold',v('w'),('*',draw13_previous)),mathv('dranow',100),mathv('drbnow',0),
        mathv('draprior',100),mathv('drbprior',0)])
    for j in range(dr13_cap):
        one=[mathv('drx','sst_drtail',('-',j),('*','sst_dravg')),
             mathv('dry','sst_drx',('+','sst_dravg'))]
        one.extend([mathv('drdenlo',v('min'),('*',-j),('+',v('sum'))),
                    mathv('drdenhi',v('max'),('*',-j),('+',v('sum'))),
                    mathv('drfloor','sst_drrivals',('-',j),('*',v('min')),('+',v('w'))),
                    low('drdenhi','sst_drfloor'),
                    transition('now',v('w')),transition('prior','sst_drold'),
                    hazard('lo','sst_drdenlo',v('w')),hazard('hi','sst_drdenhi',v('w'))])
        estimate.append(Cond(check('drslots','>',j),block(one)))
    estimate.extend([mathv(p+'prob','sst_dranow',('+','sst_drbnow')),mathv(p+'prev','sst_draprior',('+','sst_drbprior'))])
    estimate.append(mathv('drmiss',v('prob'),('*',v('prob')),('/',100),('*',v('prob')),('/',100)))
    estimate.append(mathv(p+'multi',100,('-','sst_drmiss')))
    estimate.extend(mathv(p+k,v(k),('*',-1),('+',100)) for k in ('prob','lo','hi','prev'))
    estimate.append(Cond(check(p+'prob','>',0),block([mathv(p+'wait',100,('/',v('prob'))),mathv(p+'valid',1)])))
    return [Cond(check(p+'w','>',0)+' '+check('drslots','>',0)+' '+check(p+'sum','>=',v('w')),
            Cond(check('drslots','>=',v('n')),block(full),Cond(check('drslots','<=',dr13_cap),block(estimate))))]

def draw13_calc():
    steps=[]
    for p in ('drs','drd'):
        steps.extend([mathv(p+k,0) for k in ('n','min','max','second','sum','zero','unknown','unc','prob','lo','hi','prev','multi','valid')])
        steps.append(mathv(p+'wait',-1))
    steps+=dr13_pool()+dr13_probability('drs')+dr13_probability('drd')
    for p in ('drs','drd'):
        steps.extend([mathv(p+'dom',0),mathv(p+'width','sst_'+p+'hi',('-','sst_'+p+'lo')),
            Cond(check(p+'sum','>',0),mathv(p+'dom','sst_'+p+'max',('*',100),('/','sst_'+p+'sum')))])
    return steps

def dr13_pages():
    controls=[nav(921,'短线起点 · 抽取估计','Short route draw estimate'),
              nav(922,'深层前置 · 抽取估计','Deep route draw estimate'),
              nav(923,'领域权重池','Weighted field pools'),
              nav(924,'假设与误差','Model assumptions'),
              B(721,'sst_nav_721'),B(821,'sst_nav_821'),B(901,'sst_long_home'),close]
    steps=jsteps+tech12_calc()+draw13_calc()
    # Share the unrounded country pass with the long-horizon planner.
    joint_effect(block(steps))
    display=steps+[rd(p+k,2) for p in ('drs','drd') for k in ('prob','multi','wait','lo','hi','prev','w','sum','dom')]
    def options(i):return controls[:i]+controls[i+1:]
    for index,(p,ref,entries) in enumerate((('drs','rtfirst',[(i,t['label'],dt12_index[t['key']]) for i,t in enumerate(tech11_rows,1)]),
                                           ('drd','dtnext',[(i,draw13_rows[i-1]['key'],i-1) for i in sorted(dr13_deep)]))):
        def v(k):return '[Root.sst_'+p+k+']'
        zh='\\n可计权 '+v('n')+' 项，权重 '+v('w')+' / '+v('sum')+'。每轮 [Root.sst_drslots] 个选项。\\n本轮约 §Y'+v('prob')+'%§!，简化池范围 '+v('lo')+'%–'+v('hi')+'%。\\n三轮内约 '+v('multi')+'%，平均等 '+v('wait')+' 轮，含第一轮。\\n若仅该项上轮出现，本轮约 '+v('prev')+'%。\\n\\n未读取卡面。仅按已知正权重估算，抽到后再确认。'
        en='\\n'+v('n')+' weighted entries, weight '+v('w')+' / '+v('sum')+'. [Root.sst_drslots] offers per round.\\nOne round ~§Y'+v('prob')+'%§!, model range '+v('lo')+'%–'+v('hi')+'%.\\nWithin three ~'+v('multi')+'%. Expected rounds '+v('wait')+' including first.\\nIf only this was offered last round ~'+v('prev')+'%.\\n\\nPositive known weights only. Actual hand unknown.'
        zh+='\\n最大单项占 '+v('dom')+'%。§Y若单项主导或范围过宽，单轮点估计、三轮值和平均等待均不宜用于排期。§!'
        en+='\\nLargest share '+v('dom')+'%. §YIf one weight dominates or bounds are wide, avoid planning around the point estimate, three-round chance or mean wait.§!'
        desc=[(check(ref,'=',0),'暂无可估算的起点。先查看对应路线及前置。','No available starting point. Check the route and prerequisites.')]
        for i,name,rowid in entries:
            t=draw13_rows[rowid]
            c=check(ref,'=',i)+' '
            title='§Y$'+name+'$§!'
            for a in ((1,2) if t['shift'] else (t['area'],)):
                desc.append((c+check(p+'valid','=',1)+' '+check(p+'area','=',a),
                    tri09[a]+' · '+title+zh,subjects09[a].title()+' · '+title+en))
            desc.append((c+check(p+'valid','=',0),title+'\\n本轮无法可靠估算。请核对可研门槛、缺失或归零的权重和抽取槽数。未将未知概率当成零。',
                         title+'\\nNo estimate. Check eligibility, missing or zero weights, and slot count. Unknown does not imply impossible.'))
        cpage(921+index,('短线科研 · 还要等几轮？','深层前置 · 还要等几轮？')[index],
              ('Short route draws','Deep prerequisite draws')[index],desc,display,options(index))
    cpage(923,'领域权重池','Weighted field pools',(
        '每行依次为可计权项数、权重合计、未写权重、明确归零、含未展开修正。\\n\\n短线　[Root.sst_drsn] / [Root.sst_drssum] / [Root.sst_drsunknown] / [Root.sst_drszero] / [Root.sst_drsunc]\\n深层　[Root.sst_drdn] / [Root.sst_drdsum] / [Root.sst_drdunknown] / [Root.sst_drdzero] / [Root.sst_drdunc]\\n\\n只在有起点时统计该领域。同领域共用一次扫描。未写权重和明确归零均不进分母，未展开的动态项仅取基础权重及固定乘数。',
        'Counts show positive entries / total weight / missing / zero / unresolved modifiers.\\n\\nShort   [Root.sst_drsn] / [Root.sst_drssum] / [Root.sst_drsunknown] / [Root.sst_drszero] / [Root.sst_drsunc]\\nDeep   [Root.sst_drdn] / [Root.sst_drdsum] / [Root.sst_drdunknown] / [Root.sst_drdzero] / [Root.sst_drdunc]\\n\\nOnly selected fields are scanned, once per field. Missing and zero weights are excluded. Unresolved entries use base weight and fixed factors.'),display,options(2))
    cpage(924,'假设与误差','Model assumptions',(
        f'原版 {draw13_base} 个选项加本国修正。每轮加权不放回，最多展开 {dr13_cap} 槽。槽位足够时简化池全选。\\n单列最重竞争项，其余竞争项按平均权重估算。区间按已移除权重的极值计算，仅适用于这个池。\\n三轮累计和平均等待假定各轮独立、权重不变。另测仅目标上轮出现，权重乘 {draw13_previous:g}。\\n忽略未识别的科学家、探索、脚本和变体修正。实际选择以研究界面为准。',
        f'{draw13_base} base offers plus country modifiers. Weighted sampling without replacement up to {dr13_cap} slots, or all if covered.\\nTrack the heaviest rival separately and average the rest. Bounds use extreme removed weights within this pool only.\\nThree rounds and mean wait assume independent, unchanged pools. Separate case multiplies only the previous target by {draw13_previous:g}.\\nUnresolved leader, exploration, script and swap effects omitted. Verify actual offers in game.'),[],options(3))
dr13_pages()


