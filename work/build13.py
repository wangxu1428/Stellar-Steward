"""Independent, read-only construction alternatives after the chosen package."""
def _bddata():
    out={}
    for folder,file,entries in [
        ('districts','02_rural_districts',dict(m='district_mining',e='district_generator',f='district_farming')),
        ('buildings','04_manufacturing_buildings',dict(a='building_foundry_1')),
        ('buildings','05_research_buildings',dict(p='building_physics_lab_1',s='building_biolab_1',t='building_engineering_facility_1'))]:
        src=db(folder+'/'+file+'.txt')
        values=_mgvars|_mgconstants(src)
        for k,tag in entries.items():
            body=bracket(src,tag)
            def readnum(field):
                val=_mgfield(body,field)
                return int(values.get(val,val))
            days=readnum('base_buildtime')
            cost=readnum('minerals' if folder=='districts' else 'COST')
            upkeep=readnum('energy')
            jobs=readnum('AMOUNT')
            tech=re.findall(r'\btech_\w+',bracket(body,'prerequisites'))
            assert len(tech)==1 and jobs==200 and days%30==0 and cost>0 and upkeep>0,(tag,tech,jobs,cost)
            script=re.search(r'script\s*=\s*jobs/(\w+)',body)[1]
            jobsrc=db('inline_scripts/jobs/'+script+'.txt')
            assert all('job_'+job+'_add' in jobsrc for job in _wljobs[k]),tag
            if k in 'pst':assert 'produces_add = 0.25' in compact(body) and 'planet_limit = 1' in compact(body)
            out[k]=(tag,tech[0],days//30,cost,upkeep)
    return out
_bditems=_bddata()
_bdseq={1:'m',2:'e',3:'a',4:'ma',5:'am',6:'f'}
_bdcommod=dict(m='minerals',e='energy',f='food',a='alloys')
_bdpublic='best value months first cost monthly workers miners smiths conditional alloys early feed alloymonth energy count tried worlds rejected labs labbest labpoints labpeople labcost labinput labtime labenergy laboutput'.split()

def _bdbase():
    w=[mathv('bd'+key,0) for key in _bdpublic]
    # jbalance is already net of the chosen fleet, edicts and megastructure.
    w+=[mathv('bdhalf','sst_plan_months',('/',2)),mathv('bdblocked','sst_warx'),
        Cond(p10gt('jwar')+' '+check('jearlyc','<','sst_jflcrystals'),inc('bdblocked',1))]
    for k,r in _bdcommod.items():
        w.extend([mathv('bdstart'+k,'value:sst_stock_'+r),
                  mathv('bdend'+k,('sst_jbalance_' if k in 'fa' else 'sst_end_')+r)])
        if k in 'fa':
            w.extend([mathv('bdspent','sst_jfl'+r),
                      Cond(p10gt('jmega'),inc('bdspent','sst_mg'+r)),sub('bdstart'+k,'sst_bdspent')])
        w.append(mathv('bdmid'+k,'sst_bdstart'+k,('+','sst_bdend'+k),('/',2)))
        if k in 'fa':
            w.append(Cond(p10gt('jwar'),mathv('bdmid'+k,'sst_jearly'+k,('-','sst_bdspent'))))
        w.append(mathv('bdrate'+k,'sst_bdmid'+k,('-','sst_bdstart'+k),('/','sst_bdhalf')))
    for r in tracked+['unity']:
        if r not in _bdcommod.values():
            w.append(Cond(check('end_'+r,'<',0),inc('bdblocked',1)))
    return w

def _bdworkers():
    # Only consider idle workers on planets skipped by the prior vacancy matcher.
    steps=[mathv('bdlocal','prev.trigger:num_unemployed',('/',100)),floor('bdlocal'),inc('bdworlds',1)]
    steps.extend(mathv('bdcan'+k,0) for k in list(_bditems)+['ma'])
    group=['root = { '+block([mathv('bdn','prev.trigger:pop_group_size',('/',100)),floor('bdn')])+' }']
    def room(k):
        j,g=_wljobs[k]
        return p10or('root = { is_gestalt = no } can_work_specific_job = '+j,
                     'root = { is_gestalt = yes } can_work_specific_job = '+g)
    for k in list(_bditems)+['ma']:
        valid=room(k) if len(k)==1 else p10or(room('m'),room('a'))
        group.append(Cond(valid,'root = { '+inc('bdcan'+k,'sst_bdn')+' }'))
    return ['root = { '+block(steps)+' }','every_owned_pop_group = { limit = { is_unemployed = yes } '+block(group)+' }']

def _bdgate(k):
    tag,tech,_,_,_=_bditems[k]
    gate='root = { has_technology = '+tech+' } '
    if k in 'mef':
        gate+='num_free_districts = { type = any value >= 1 } num_free_districts = { type = '+tag+' value >= 1 }'
        if k=='f':gate+=' NOT = { has_modifier = wooden_planet } root = { is_anglers_empire = no }'
    else:
        gate+='free_building_slots > 0 NOT = { has_modifier = slave_colony } '
        if k=='a':gate+='has_any_industrial_zone = yes'
        else:
            gate+='has_any_research_zone = yes NOR = { has_modifier = penal_colony '
            gate+=' '.join('has_building = '+tag[:-1]+str(n) for n in (1,2,3))+' }'
    return gate

def _bdledger():
    # Each segment is affine. Test its endpoints including the wartime
    # midpoint. Reserve both mineral bills on day one, even for the second job.
    w=[inc('bdtried',1),mathv('bdprofit',0),mathv('bdincome',0),
       mathv('bdraw','sst_bdqa',('*','sst_pb')),mathv('bdgross','sst_bdqa',('*','sst_py')),
       mathv('bdrm','sst_bdqm',('*','sst_wlym')),mathv('bdrf','sst_bdqf',('*','sst_wlyf')),
       mathv('bdre','sst_bdqe',('*','sst_wlye')),mathv('bdra','sst_bdgross'),
       mathv('bdgap','sst_bddone',('-','sst_bdwhen')),
       mathv('bdwork','sst_plan_months',('-','sst_bddone')),mathv('bdhalfwork','sst_bdhalf',('-','sst_bddone'))]
    # r* is the full incremental monthly flow. x* covers only the period
    # after the first completion and before the second.
    w.extend([mathv('bdx'+k,0) for k in _bdcommod])
    w.extend([Cond(p10eq('bdtrial',4),mathv('bdxm','sst_bdrm')),
              Cond(p10eq('bdtrial',5),block([mathv('bdxa','sst_bdgross'),
                   Cond('is_catalytic_empire = yes',sub('bdxf','sst_bdraw'),sub('bdxm','sst_bdraw'))])),
              Cond('is_catalytic_empire = yes',sub('bdrf','sst_bdraw'),sub('bdrm','sst_bdraw')),
              sub('bdre','sst_bdupkeep'),sub('bdxe','sst_bdupfirst')])
    tests=[]
    for k,r in _bdcommod.items():
        w.extend([mathv('bdopen','sst_bdstart'+k),mathv('bdbetween','sst_bdx'+k,('*','sst_bdgap')),
                  mathv('bdgain'+k,'sst_bdr'+k,('*','sst_bdwork'),('+','sst_bdbetween')),
                  mathv('bdfront'+k,'sst_bdr'+k,('*','sst_bdhalfwork'),('+','sst_bdbetween'))])
        if k=='m':w.extend([sub('bdopen','sst_bdbill'),sub('bdgainm','sst_bdbill'),sub('bdfrontm','sst_bdbill')])
        w.extend([mathv('bdone'+k,'sst_bdrate'+k,('*','sst_bdwhen'),('+','sst_bdopen')),
                  mathv('bdtwo'+k,'sst_bdrate'+k,('*','sst_bddone'),('+','sst_bdopen'),('+','sst_bdbetween')),
                  mathv('bdhalfbal'+k,'sst_bdmid'+k,('+','sst_bdfront'+k)),
                  mathv('bdlast'+k,'sst_bdend'+k,('+','sst_bdgain'+k)),
                  mathv('bdv','sst_bdgain'+k,('*','sst_plan_price_'+r)),inc('bdprofit','sst_bdv'),
                  mathv('bdv','sst_bdr'+k,('*','sst_plan_price_'+r)),inc('bdincome','sst_bdv')])
        tests.extend(check('bd'+s+k,'>=',0) for s in ('one','two','halfbal','last'))
    save=[mathv('bd'+k,'sst_bd'+v) for k,v in dict(best='trial',value='profit',months='done',first='when',
        cost='bill',monthly='income',conditional='building',alloys='gaina',early='fronta',
        feed='raw',alloymonth='gross',energy='upkeep').items()]
    save.extend([mathv('bdworkers','sst_bdpeople',('*',100)),mathv('bdminers','sst_bdqm',('*',100)),
                 mathv('bdsmiths','sst_bdqa',('*',100)),'prev = { save_event_target_as = sst_bdsite }'])
    tests+=[check('bdstartm','>=','sst_bdbill'),p10gt('bdprofit'),check('bdhalfwork','>=',0)]
    w.append(Cond(' '.join(tests),block([inc('bdcount',1),Cond(check('bdprofit','>','sst_bdvalue'),block(save))]),
                  inc('bdrejected',1)))
    return block(w)

def _bdplans(action):
    out=[]
    for idx,seq in _bdseq.items():
        first=_bditems[seq[0]]
        cost=sum(_bditems[k][3] for k in seq)
        months=sum(_bditems[k][2] for k in seq)
        upkeep=sum(_bditems[k][4] for k in seq)
        proposals=[]
        for n in (1,2):
            for u in ((1,2) if len(seq)==2 else (0,)):
                assigned=dict(zip(seq,(n,u)))
                need=[check('bdcan'+k,'>=',v) for k,v in assigned.items()]
                need.append(check('bdlocal','>=',n+u))
                if u:need.append(check('bdcanma','>=',n+u))
                values=[mathv('bdq'+k,assigned.get(k,0)) for k in _bdcommod]
                proposals.append(Cond(' '.join(need),block(values+[mathv('bdpeople',n+u),action])))
        setup=[mathv('bdtrial',idx),mathv('bdwhen',first[2]),mathv('bddone',months),mathv('bdbill',cost),
               mathv('bdupkeep',upkeep),mathv('bdupfirst',first[4]),mathv('bdbuilding',int('a' in seq))]
        out.append(Cond(' '.join(_bdgate(k) for k in seq),'root = { '+block(setup+proposals)+' }'))
    return out

def _bdlabs():
    labs=[]
    # Compare stand-alone alternatives only, without converting research to trade.
    for idx,k in enumerate('pst',1):
        tag,tech,months,cost,upkeep=_bditems[k]
        trials=[]
        for n in (1,2):
            body=[mathv('bdspan','sst_plan_months',('-',months)),mathv('bdsci',3.25*n,('*','sst_bdspan')),
                  mathv('bdlabdraw','sst_wlper',('*',n)),mathv('bdlabspend','sst_bdlabdraw',('*','sst_bdspan')),
                  mathv('bdlabm','sst_bdendm',('-',cost)),mathv('bdlabe','sst_bdspan',('*',-upkeep),('+','sst_bdende')),
                  mathv('bdlabc','sst_end_consumer_goods'),
                  Cond('is_machine_empire = yes',sub('bdlabe','sst_bdlabspend'),
                       Cond('is_hive_empire = yes',sub('bdlabm','sst_bdlabspend'),sub('bdlabc','sst_bdlabspend')))]
            test=' '.join([p10gt('wlper'),p10gt('bdspan'),check('bdstartm','>=',cost),p10eq('pissues',0),
                          p10eq('jfront',0)]+[check('bdlab'+r,'>=',0) for r in 'mec'])
            save=[mathv('bdlabbest',idx),mathv('bdlabpoints','sst_bdsci'),mathv('bdlabpeople',n*100),
                  mathv('bdlabcost',cost),mathv('bdlabtime',months),mathv('bdlabinput','sst_bdlabdraw'),
                  mathv('bdlabenergy',upkeep),mathv('bdlaboutput',3.25*n),
                  'prev = { save_event_target_as = sst_bdlabsite }']
            better=p10or(check('bdsci','>','sst_bdlabpoints'),
                         check('bdsci','=','sst_bdlabpoints')+' '+p10eq('plan_slow',idx-1))
            body.append(Cond(test,block([inc('bdlabs',1),Cond(better,block(save))])))
            trials.append(Cond(check('bdcan'+k,'>=',n)+' '+check('bdlocal','>=',n),block(body)))
        labs.append(Cond(_bdgate(k),'root = { '+block(trials)+' }'))
    return labs

def build13_calc():
    ledger=_bdledger()
    action=joint_effect(ledger)
    scratch=sorted(set(re.findall(r'set_variable = \{ which = sst_(bd\w+)',ledger)))
    w=_bdbase()+[mathv(k,0) for k in scratch]
    noopen='NOR = { '+' '.join('has_available_jobs = '+j for jobs in _wljobs.values() for j in jobs)+' }'
    gate=('uses_district_set = standard sst_domestic_pause = no has_building_construction = no num_unemployed >= 100 '
          'NOR = { has_modifier = resort_colony has_carrier_flag = arcology_project_construction } '+noopen)
    planet='every_owned_planet = { limit = { '+gate+' } '+block(_bdworkers()+_bdplans(action)+_bdlabs())+' }'
    w.append(Cond('is_wilderness_empire = no is_nomadic = no is_fallen_empire_spiritualist = no '
                  'NOT = { has_country_flag = fallen_empire_1 } '+p10eq('bdblocked',0)+' '+
                  check('bdstartm','>=',min(x[3] for x in _bditems.values())),planet))
    return w

def _bdpages():
    home=B(901,'sst_long_home')
    menu=nav(931,'本地施工 · 投产次序','Construction sequence')
    research=nav(932,'实验室 · 科研回报','Research alternatives')
    scope=nav(933,'施工条件与预算','Construction assumptions')
    steps=jsteps+build13_calc()
    labels=[('无正回报的可负担方案。先查矿物、空闲人口和施工条件。','No affordable positive return. Check minerals, idle labor and site eligibility.'),
            ('采矿区','Mining district'),('发电区','Generator district'),('合金铸造厂','Alloy Foundry'),
            ('先采矿区，后铸造厂','Mine then foundry'),('先铸造厂，后采矿区','Foundry then mine'),('农业区','Agriculture district')]
    desc=[]
    for idx,(cn,en) in enumerate(labels):
        if idx:
            cn='[event_target:sst_bdsite.GetName] · '+cn+'\\n预留 [Root.sst_bdcost] 矿物，需 [Root.sst_bdworkers] 人。第 [Root.sst_bdfirst] 个月末首次完工，第 [Root.sst_bdmonths] 月末全部完工。\\n满产月增 [Root.sst_bdmonthly] 贸易等值，期末净增 [Root.sst_bdvalue]。含维护和原料。前半程增 [Root.sst_bdearly] 合金，全期增 [Root.sst_bdalloys]。'
            en='[event_target:sst_bdsite.GetName] · '+en+'\\nReserve [Root.sst_bdcost] minerals. [Root.sst_bdworkers] workers. First finish month [Root.sst_bdfirst], last [Root.sst_bdmonths].\\nNet [Root.sst_bdmonthly] trade/month at full production. Horizon gain [Root.sst_bdvalue] after costs. Extra alloys [Root.sst_bdearly] early, [Root.sst_bdalloys] total.'
            if 'a' in _bdseq[idx]:
                cn+='\\n采矿 [Root.sst_bdminers] 人，冶金 [Root.sst_bdsmiths] 人。每月 [Root.sst_bdfeed] 原料炼 [Root.sst_bdalloymonth] 合金。请复核建筑槽。'
                en+='\\nMining [Root.sst_bdminers], forge [Root.sst_bdsmiths] workers. [Root.sst_bdfeed] inputs → [Root.sst_bdalloymonth] alloys/month. Check slot.'
        desc.append((p10eq('bdbest',idx),cn+'\\n基础工期与产量，实际排队和修正请在星球确认。',en+'\\nBase times and yields. Verify queues and modifiers.'))
    cpage(931,'本地施工 · 先做什么','What to build first',desc,steps,[research,scope,home,close])
    desc=[(p10eq('bdlabbest',0),'没有满足科技、人口和维护预算的专业实验室。','No specialized lab meets tech, staffing and upkeep requirements.')]
    for i,(cn,en) in enumerate([('物理','Physics'),('社会','Society'),('工程','Engineering')],1):
        desc.append((p10eq('bdlabbest',i),
            '[event_target:sst_bdlabsite.GetName] · '+cn+'实验室\\n需 [Root.sst_bdlabcost] 矿物、[Root.sst_bdlabpeople] 人。工期 [Root.sst_bdlabtime] 月，完工后每月新增 [Root.sst_bdlaboutput] 点，窗内共 [Root.sst_bdlabpoints] 点。\\n每月建筑耗能 [Root.sst_bdlabenergy]，岗位另耗 [Root.sst_bdlabinput]。按文明使用消费品、矿物或能量。与经济施工二选一，请复核专业区槽位。',
            '[event_target:sst_bdlabsite.GetName] · '+en+' lab\\n[Root.sst_bdlabcost] minerals, [Root.sst_bdlabpeople] workers. [Root.sst_bdlabtime] months to build. +[Root.sst_bdlaboutput]/month, [Root.sst_bdlabpoints] total.\\nBuilding upkeep [Root.sst_bdlabenergy] energy, jobs [Root.sst_bdlabinput] goods, minerals or energy/month. Alternative to economic work. Check slot.'))
    cpage(932,'专业实验室 · 独立备选','Specialized lab alternative',desc,steps,[menu,scope,home,close])
    cpage(933,'施工条件与预算','Construction assumptions',(
        '初筛 [Root.sst_bdworlds] 星球。经济排程 [Root.sst_bdtried] 项，通过 [Root.sst_bdcount] 项。实验室备选 [Root.sst_bdlabs] 项。\\n仅看标准区划、无建筑施工且没有上一轮可用岗位的星球。按每组 100 人核实工种。两项工程预留全部矿物，依次竣工，次月投产。核对开工、阶段末、战时前半程和期末资金。未计帝国规模变化、专精效果和价格波动。',
        '[Root.sst_bdworlds] sites, [Root.sst_bdcount] of [Root.sst_bdtried] economic schedules positive. [Root.sst_bdlabs] lab options.\\nStandard districts, no building under construction or openings in the prior labor model. Qualified groups of 100. Reserve both mineral bills upfront. Output starts after completion. Check milestones, wartime midpoint and closing cash. No size, designation or price changes.'),
        steps,[menu,research,home,close])
_bdpages()
