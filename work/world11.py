"""On-demand, planet-local matching. All counters stay on the country."""
_wljobs = dict(e=jobgroups[0],f=jobgroups[1],m=jobgroups[2],c=['artisan','artisan_drone'],
               a=jobgroups[3],p=['physicist','calculator_physicist'],
               s=['biologist','calculator_biologist'],t=['engineer','calculator_engineer'])
_wlres = dict(e='energy',f='food',m='minerals',c='consumer_goods',a='alloys')
emit('common/script_values/sst_world11.txt','\n'.join(
    'sst_wlopen_'+j+' = { base = 0 complex_trigger_modifier = { trigger = free_jobs_of_type parameters = { job = '+j+' } mode = add } }'
    for jobs in _wljobs.values() for j in jobs))

def _wlcap(k,v):
    return Cond(check(k,'>','sst_'+v),mathv(k,'sst_'+v))

def _wltake(k,gate='',target=False):
    # Both vacancy and aptitude must refer to exactly the same job.
    demand = 'wlneed'+k if k in _wlres else 'wlroom'
    body=[]
    for j in _wljobs[k]:
        slot='wlv_'+j
        use=[mathv('wln','sst_wlpool'),_wlcap('wln',slot),_wlcap('wln',demand)]
        if k=='c':
            use += [_wlcap('wln','wlarts'),sub('wlarts','sst_wln')]
        if k in 'pst':
            if target:use.append(_wlcap('wln','wltarget'+k))
            use += [inc('wllab','sst_wln'),sub('wltarget'+k,'sst_wln')]
        use += [sub(slot,'sst_wln'),sub(demand,'sst_wln'),sub('wlpool','sst_wln'),
                sub('wllocal','sst_wln'),inc('wl'+k,'sst_wln'),inc('wlhere'+k,'sst_wln'),
                inc('wlhere','sst_wln')]
        body.append(Cond('can_work_specific_job = '+j+' root = { '+gate+' '+p10gt('wlpool')+' '+p10gt(slot)+' '+p10gt(demand)+' }',
                         'root = { '+block(use)+' }'))
    return block(body)

def _wl_planets():
    begin=[mathv('wlhere',0),mathv('wllocal','prev.trigger:num_unemployed',('/',100)),floor('wllocal')]
    begin.extend(mathv('wlhere'+k,0) for k in _wljobs)
    planet=['root = { '+block(begin)+' }']
    for jobs in _wljobs.values():
        for j in jobs:
            k='wlv_'+j
            planet.append(Cond('has_available_jobs = '+j,
              'root = { '+mathv(k,'prev.value:sst_wlopen_'+j,('/',100))+' '+floor(k)+' }',
              'root = { '+mathv(k,0)+' }'))
    people=['root = { '+block([mathv('wlpool','prev.trigger:pop_group_size',('/',100)),floor('wlpool'),_wlcap('wlpool','wllocal')])+' }']
    people.extend(_wltake(k) for k in 'efmc')
    people.append(_wltake('a',p10eq('wlsci',0)))
    # Three research groups maximum, matching the national search. Use its
    # target mix first, then the slowest field and finally any eligible field.
    for k in 'pst':people.append(_wltake(k,p10gt('wltarget'+k),True))
    for i,k in enumerate('pst'):people.append(_wltake(k,p10eq('plan_slow',i)))
    for k in 'pst':people.append(_wltake(k))
    people.append(_wltake('a',p10eq('wlsci',1)))
    planet.append('every_owned_pop_group = { limit = { is_unemployed = yes root = { '+p10gt('wllocal')+' } } '+block(people)+' }')
    end=[Cond(p10gt('wlhere'),block([inc('wlcount',1),inc('wlworkers','sst_wlhere')]))]
    for group,roles in [('industry','efmca'),('study','pst')]:
        end.append(mathv('wlsum',0,*[('+','sst_wlhere'+k) for k in roles]))
        end.append(Cond(check('wlsum','>','sst_wl'+group),block([
            mathv('wl'+group,'sst_wlsum'),'prev = { save_event_target_as = sst_wl'+group+' }',
            *[mathv('wl'+group+k,'sst_wlhere'+k) for k in roles]])))
    planet.append('root = { '+block(end)+' }')
    return 'every_owned_planet = { limit = { num_unemployed >= 100 } '+block(planet)+' }'

def world11_calc():
    w=[mathv('wl'+k,0) for k in [*_wljobs,'count','workers','lab','sci','room','industry','study',
                                  'targetp','targets','targett']]
    for g,roles in [('industry','efmca'),('study','pst')]:
        w.extend(mathv('wl'+g+k,0) for k in roles)
    w += [mathv('wlye',6),mathv('wlyf',6),mathv('wlym',4),mathv('wlyc',6),mathv('wlcostc',6),
          Cond('is_robot_empire = yes',block([mathv('wlye',8),mathv('wlyf',5)])),
          Cond('is_gestalt = yes is_nomadic = yes',inc('wlye',4)),
          Cond('is_gestalt = yes is_robot_empire = yes is_catalytic_empire = yes',mathv('wlyf',6)),
          Cond('is_catalytic_empire = yes',block([mathv('wlyc',7.5),mathv('wlcostc',9)])),
          Cond('is_gestalt = yes',block([mathv('wlyc',10),mathv('wlcostc',10),Cond('is_catalytic_empire = yes',mathv('wlcostc',15))])),
          mathv('wlfeed','sst_end_minerals'),Cond('is_catalytic_empire = yes',mathv('wlfeed','sst_end_food')),
          mathv('wlneeda','sst_pgroups'),mathv('wlper','sst_costlab',('/',3)),
          mathv('wlbudget','sst_end_consumer_goods'),
          Cond('is_machine_empire = yes',mathv('wlbudget','sst_end_energy')),
          Cond('is_hive_empire = yes',mathv('wlbudget','sst_end_minerals')),
          mathv('wlrate','sst_wlbudget',('/','sst_plan_months')),_wlcap('wlrate','supply'),low('wlrate'),
          Cond(p10gt('wlper'),block([mathv('wlroom','sst_wlrate',('/','sst_wlper')),floor('wlroom'),
                                     Cond(check('wlroom','>',3),mathv('wlroom',3))])),
          Cond(p10eq('jwar',1)+' '+p10gt('pleft'),mathv('wlroom',0)),
          Cond(p10eq('jwar',0)+' '+p10mode(1)+' '+p10eq('pleft',0),mathv('wlsci',1))]
    for k in 'efmc':
        w += [mathv('wlneed'+k,'sst_end_'+_wlres[k],('*',-1),('/','sst_plan_months'),('/','sst_wly'+k)),ceil('wlneed'+k),low('wlneed'+k)]
    # Hives pay for researchers and sometimes for artisans from the same
    # mineral pool. Reserve feasible goods relief before growing research.
    w += [mathv('wlarts','sst_wlfeed',('/','sst_plan_months'),('/','sst_wlcostc')),floor('wlarts'),low('wlarts'),
          _wlcap('wlarts','wlneedc'),
          Cond('is_hive_empire = yes is_catalytic_empire = no '+p10gt('wlper'),block([
              mathv('wlshared','sst_wlarts',('*','sst_wlcostc')),
              mathv('wlremain','sst_wlbudget',('/','sst_plan_months'),('-','sst_wlshared'),('/','sst_wlper')),
              floor('wlremain'),low('wlremain'),_wlcap('wlroom','wlremain')]))]
    for idx,counts in enumerate(allocations,1):
        w.append(Cond(p10eq('bestcase',idx),block([mathv('wltarget'+k,q) for k,q in zip('pst',counts)])))
    w += [Cond('is_catalytic_empire = yes is_variable_set = sst_jguard '+p10gt('jguard'),block([
        mathv('wlmidfood','sst_end_food',('+','value:sst_stock_food'),('-','sst_jfbill'),('/','sst_plan_months'),('/','sst_wlcostc')),
        floor('wlmidfood'),low('wlmidfood'),_wlcap('wlarts','wlmidfood')]))]
    w += [_wl_planets(),'multiply_variable = { which = sst_wlworkers value = 100 }',
          mathv('wlforge','sst_wla'),mathv('wlrefund','sst_wlneeda',('*','sst_pb')),
          mathv('wlartuse','sst_wlc',('*','sst_wlcostc')),sub('wlrefund','sst_wlartuse'),
          mathv('wllabcost','sst_wllab',('*','sst_wlper')),
          mathv('wld_alloys','sst_wlneeda',('*','sst_py'),('*',-1))]
    for k in 'efmc':w.append(mathv('wld_'+_wlres[k],'sst_wl'+k,('*','sst_wly'+k)))
    w += [Cond('is_catalytic_empire = yes',inc('wld_food','sst_wlrefund'),inc('wld_minerals','sst_wlrefund')),
          Cond('is_machine_empire = yes',sub('wld_energy','sst_wllabcost'),
            Cond('is_hive_empire = yes',sub('wld_minerals','sst_wllabcost'),sub('wld_consumer_goods','sst_wllabcost')))]
    for r in _wlres.values():w.append(mathv('wlend_'+r,'sst_wld_'+r,('*','sst_plan_months'),('+','sst_end_'+r)))
    w += [mathv('wlshort','sst_wlend_alloys',('*',-1)),low('wlshort')]
    return w

def _wl_pages():
    plan=joint11_inputs()+world11_calc()
    home=B(701,'sst_joint_home')
    main=nav(731,'多星球岗位分配','Multi-planet staffing')
    costs=nav(732,'按实际可配人数重算','Revised balance')
    buttons=[nav(733,'民生与冶金优先星球','Priority production world'),nav(734,'科研优先星球','Priority research world'),costs,home,close]
    cn='\\n可调配 [Root.sst_wlworkers] 人，涉及 [Root.sst_wlcount] 星。每组 100 人。\\n发电 [Root.sst_wle]　农业 [Root.sst_wlf]　采矿 [Root.sst_wlm]　消费品 [Root.sst_wlc]\\n冶金 [Root.sst_wlforge] / [Root.sst_pgroups]　尚缺 [Root.sst_wlneeda] 组\\n物理 [Root.sst_wlp]　社会 [Root.sst_wls]　工程 [Root.sst_wlt]\\n\\n逐星按失业人口组与合格空岗估算，未满整组略过。仅作建议，不自动调岗。'
    en='\\n[Root.sst_wlworkers] people on [Root.sst_wlcount] worlds, 100 per group.\\nPower [Root.sst_wle]   Food [Root.sst_wlf]   Mines [Root.sst_wlm]   Goods [Root.sst_wlc]\\nForge [Root.sst_wlforge] / [Root.sst_pgroups], missing [Root.sst_wlneeda]\\nPhys [Root.sst_wlp]   Soc [Root.sst_wls]   Eng [Root.sst_wlt]\\n\\nLocal idle groups and eligible openings only. Partial groups skipped. No reassignment.'
    cpage(731,'多星球 · 岗位分配','Planet staffing',match_group([
        (p10eq('wlsci',1),'先保民生，再按科研偏好分岗，余力补合金。'+cn,'Basics first, then research and alloys.'+en),
        ('always = yes','先保民生，再补合金，最后扩科研。'+cn,'Basics first, then alloys and research.'+en)]),plan,buttons)
    def rows(labels):
        return '\\n'.join(name+'   [Root.sst_wld_'+r+']   /   [Root.sst_wlend_'+r+']' for r,name in zip(_wlres.values(),labels))
    cpage(732,'供需 · 把空岗算进去','Staffing-adjusted supply',(
        '相对原计划的月变化 / [Root.sst_plan_months] 月后库存\\n'+rows(['能量','食物','矿物','消费品','合金'])+'\\n\\n假设计划月单成交、基础配方即时投产。返还空缺冶金岗原料，扣回未产合金。已扣科研维护 [Root.sst_wllabcost]／月。未计效率和特殊配方。',
        'Monthly change vs plan / Stock after [Root.sst_plan_months] months\\n'+rows(['Energy','Food','Minerals','Goods','Alloys'])+'\\n\\nAssumes orders fill and base jobs start now. Credits unused inputs, removes unstaffed output. Lab upkeep [Root.sst_wllabcost]/mo included. No variants or efficiency.'),plan,[main,home,close])
    for i,g,roles,names,labels in [(733,'industry','efmca',['发电','农业','采矿','消费品','冶金'],['Power','Food','Mining','Goods','Forge']),
                                    (734,'study','pst',['物理','社会','工程'],['Physics','Society','Engineering'])]:
        def breakdown(words):
            return '\\n'.join(name+'   [Root.sst_wl'+g+k+']' for k,name in zip(roles,words))
        target='§Y[event_target:sst_wl'+g+'.GetName]§!'
        cpage(i,*loc['sst_nav_'+str(i)],[(p10eq('wl'+g,0),'此类岗位没有新增整组分配。','No additional complete groups in this category.'),
            (p10gt('wl'+g),'先看 '+target+'。本类分配最多，共 [Root.sst_wl'+g+'] 组。\\n'+breakdown(names)+'\\n\\n已计入全国汇总，勿重复相加。','Start on '+target+', most groups in category ([Root.sst_wl'+g+']).\\n'+breakdown(labels)+'\\n\\nAlready counted nationally.')],
            plan,[main,costs,home,close])

_wl_pages()
