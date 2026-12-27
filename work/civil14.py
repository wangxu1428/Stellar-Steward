"""On-demand domestic triage. Only transient country variables and event targets."""

def civil14_calc():
    # unrest.50 and .54 are separate checks. Only the former excludes doomsday
    # planets and pending unrest.55. Neither the annual gate nor unrest_timer
    # proves that this particular planet will be the eventual focal world.
    def root(*body):
        return 'root = { '+block(body)+' }'
    def capture():
        return block(['prev = { save_event_target_as = sst_cvsite }']+
                     [mathv('cv'+name,'prev.trigger:'+key) for name,key in (
                         ('stability','planet_stability'),('people','pop_amount'),
                         ('jobs','num_unemployed'),('amen','free_amenities'),
                         ('housing','free_housing'),('army','planet_garrison_strength'))])
    fields=('held new controlled low timers join eligible ticking live ideological '
            'kind approach stability people jobs amen housing army progress rate score '
            'xkind xapproach xprogress xrate xscore xstability').split()
    w=[mathv('cv'+k,0) for k in fields]
    standard='is_situation_type = situation_planetary_revolt'
    ideology='is_situation_type = situation_ideological_revolt'
    controlled='is_colony = yes is_under_colonization = no is_controlled_by = owner'
    # Read cached progress directly from a live situation. Its existing stage
    # already modifies stability. Never invoke the pre-start -10 estimate here.
    saves=[mathv('cv'+k,'sst_cvx'+k) for k in ('kind','approach','progress','rate')]
    livebetter=p10or(p10eq('cvkind',0),check('cvxprogress','>','sst_cvprogress'),
                      p10eq('cvxprogress','sst_cvprogress')+' '+check('cvxrate','>','sst_cvrate'))
    live=[root(inc('cvlive',1),mathv('cvxkind',6),mathv('cvxapproach',0),
               mathv('cvxprogress','prev.trigger:situation_progress'),
               mathv('cvxrate','prev.trigger:situation_monthly_progress')),
          Cond(ideology,root(inc('cvideological',1),mathv('cvxkind',7)))]
    for i,key in enumerate(('do_nothing','distribute_amenities','crackdown'),1):
        live.append(Cond(standard+' current_situation_approach = approach_revolt_'+key,
                         root(mathv('cvxapproach',i))))
    live.append(Cond('exists = target','target = { '+Cond('is_owned_by = root '+controlled,
                root(Cond(livebetter,block(saves+[capture()]))))+' }'))
    w.append('every_situation = { limit = { OR = { '+standard+' '+ideology+' } } '+block(live)+' }')

    timer='has_carrier_flag = unrest_timer'
    lowstab='planet_stability < 25'
    join='has_modifier = instability_join_revolt planet_stability < 35'
    start=('planet_stability < 25 pop_amount >= 1000 has_ground_combat = no has_orbital_bombardment = no '
           'NOR = { is_planet_class = pc_cosmogenesis_world has_carrier_flag = 3_year_owner_change_flag '
           'has_carrier_flag = recent_revolt_attempt } '
           'root = { is_country_type = default NOT = { has_country_flag = had_recent_successful_rebellion } } '
           'OR = { root = { is_gestalt = yes } any_owned_species = { species_has_happiness_with_owner = root } } '
           'OR = { '+timer+' AND = { is_doomsday_planet = no root = { NOT = { has_active_event = { unrest.55 } } } } }')
    # A numerical risk ranking, not the game's focal selection rule.
    better=p10or(check('cvxkind','>','sst_cvkind'),
            p10eq('cvxkind','sst_cvkind')+' '+p10or(check('cvxscore','>','sst_cvscore'),
            p10eq('cvxscore','sst_cvscore')+' '+check('cvxstability','<','sst_cvstability')))
    pick=block([mathv('cvkind','sst_cvxkind'),mathv('cvscore','sst_cvxscore'),capture()])
    assess=[root(mathv('cvxkind',1),mathv('cvxscore',0),mathv('cvxstability','prev.trigger:planet_stability')),
            Cond(timer,root(mathv('cvxkind',2))),
            Cond(start,root(mathv('cvxscore','prev.value:potential_revolt_situation_monthly_progress_estimation'),
                    Cond(p10gt('cvxscore'),Cond(p10eq('cvxkind',2),
                        block([mathv('cvxkind',4),inc('cvticking',1)]),
                        block([mathv('cvxkind',3),inc('cveligible',1)]))))),
            Cond(join,root(mathv('cvxkind',5))),root(Cond(better,pick))]
    scan=[root(inc('cvcontrolled',1)),Cond(lowstab,root(inc('cvlow',1))),
          Cond(timer,root(inc('cvtimers',1))),Cond(join,root(inc('cvjoin',1))),
          Cond('root = { '+p10eq('cvlive',0)+' } OR = { '+lowstab+' '+timer+' AND = { '+join+' } }',block(assess))]
    w.append('every_owned_planet = { '+Cond('is_under_colonization = yes',root(inc('cvnew',1)),
             Cond('is_colony = yes',block([root(inc('cvheld',1)),
                    Cond('is_controlled_by = owner',block(scan))])))+' }')

    # The observed net already pays the selected approach. Compare one alternative
    # at a time. Two gestalt approaches have the same base unity upkeep.
    for key,name in (('c','consumer_goods'),('u','unity')):
        w.extend([mathv('cvstock'+key,'value:sst_stock_'+name),
                  mathv('cvflow'+key,'value:sst_flow_'+name),
                  mathv('cvbase'+key,'sst_cvflow'+key,('*',12),('+','sst_cvstock'+key)),
                  mathv('cvdrain'+key,'sst_cvflow'+key,('*',-1)),low('cvdrain'+key)])
    w.extend([mathv('cvcase',0),Cond(p10eq('cvlive',0),mathv('cvcase',1)),
              Cond(p10eq('cvkind',6)+' '+p10gt('cvapproach'),mathv('cvcase','sst_cvapproach',('+',1))),
              mathv('cvdistnet','sst_cvflowc'),mathv('cvdiststock','sst_cvstockc'),
              mathv('cvcracknet','sst_cvflowu'),mathv('cvcrackstock','sst_cvstocku'),
              Cond('is_gestalt = yes',block([mathv('cvdistnet','sst_cvflowu'),
                    mathv('cvdiststock','sst_cvstocku')]))])
    # Case 0 is an ideological, inaccessible or unknown approach. Never present
    # the ordinary revolt prices as actual alternatives in that case.
    for mode,cost in (('dist',20),('crack',30)):
        key='cv'+mode
        upkeep=Cond('is_gestalt = yes',Cond(check('cvcase','<',3),sub(key+'net',30)),
                    Cond('NOT = { '+p10eq('cvcase',3 if mode=='dist' else 4)+' }',sub(key+'net',cost)))
        w.extend([mathv(key+'state',0),mathv(key+'end',0),
                  Cond(p10gt('cvcase'),block([upkeep,
                       mathv(key+'end','sst_'+key+'net',('*',12),('+','sst_'+key+'stock')),
                       Cond(check(key+'net','>=',0),mathv(key+'state',1),
                            Cond(check(key+'end','>=',0),mathv(key+'state',2),mathv(key+'state',3)))]))])
    return w


def civil14_init(home_id=1001,home_key='sst_nav_1001'):
    w=civil14_calc()
    home=B(home_id,home_key)
    overview=nav(1201,'内政预警 · 稳定与叛乱','Domestic risks · Stability and revolt')
    repair=nav(1202,'优先处理哪颗星？','Which colony needs help first?')
    costs=nav(1203,'局势对策 · 供养预算','Situation approach budgets')
    site='§Y[event_target:sst_cvsite.GetName]§!\\n'
    stats=('\\n\\n持有殖民地 [Root.sst_cvheld]，可控 [Root.sst_cvcontrolled]，另有殖民中 [Root.sst_cvnew]。\\n稳定低于 25 [Root.sst_cvlow]   计时标记 [Root.sst_cvtimers]   局势 [Root.sst_cvlive]   可能跟随 [Root.sst_cvjoin]\\n计数可重叠。计时标记不代表必然起义。',
           '\\n\\nColonies [Root.sst_cvheld], controlled [Root.sst_cvcontrolled], colonizing [Root.sst_cvnew] more.\\nStability below 25 [Root.sst_cvlow]   Timers [Root.sst_cvtimers]   Situations [Root.sst_cvlive]   Potential joiners [Root.sst_cvjoin]\\nCounts overlap. A timer does not guarantee revolt.')
    focus=[
        ('无可控目标。请核对事件或占领状态。','No controlled target. Check events or occupation.'),
        ('稳定度低于 25，当前未通过起事筛查。','Stability below 25. Initial screening fails.'),
        ('仍有计时标记，当前复查条件未通过。','Timer present. Current recheck fails.'),
        ('周年检查候选，局势启动后估计每月 +[Root.sst_cvscore]。','Annual check candidate. Estimated monthly change after onset +[Root.sst_cvscore].'),
        ('已有计时标记，复查候选。启动后估计每月 +[Root.sst_cvscore]。','Timer active. Eligible for recheck. Estimated monthly change after onset +[Root.sst_cvscore].'),
        ('可能跟随叛乱，先把稳定度拉回 35。','Potential joiner. Restore stability to 35 first.'),
        ('§R行星叛乱局势§!','§RPlanetary revolt situation§!'),
        ('§R意识形态叛乱局势§!','§RIdeological revolt situation§!')]
    rows=[]
    for i,(z,e) in enumerate(focus):
        gate=p10eq('cvkind',i)
        if i==0:
            rows.append((gate+' '+p10eq('cvlive',0),'可控殖民地暂无低稳或计时预警。'+stats[0],
                          'No low stability or timer warnings on controlled colonies.'+stats[1]))
            gate+=' '+p10gt('cvlive')
        if i>=6:
            z+='\\n进度 [Root.sst_cvprogress] / 100，上月变化 [Root.sst_cvrate]。'
            e+='\\nProgress [Root.sst_cvprogress] / 100, last monthly change [Root.sst_cvrate].'
        if i in (2,4):
            z+='\\n通常在初查后 300 至 359 天复查，文化冲击会延后。剩余天数未知。'
            e+='\\nNormal recheck 300–359 days after initial screening. Culture shock delays it. Time left unknown.'
        rows.append((gate,(site if i else '')+z+stats[0],(site if i else '')+e+stats[1]))
    cpage(1201,'内政预警 · 稳定与叛乱','Domestic risks · Stability and revolt',rows,w,[repair,costs,home,close])

    data=site+'稳定 [Root.sst_cvstability]   人口 [Root.sst_cvpeople]   失业 [Root.sst_cvjobs]\\n舒适度余量 [Root.sst_cvamen]   住房余量 [Root.sst_cvhousing]   驻军实力 [Root.sst_cvarmy]\\n\\n'
    info=site+'Stability [Root.sst_cvstability]   Pops [Root.sst_cvpeople]   Jobless [Root.sst_cvjobs]\\nFree amenities [Root.sst_cvamen]   Housing [Root.sst_cvhousing]   Garrison [Root.sst_cvarmy]\\n\\n'
    fixes=match_group([
        (p10eq('cvkind',7),'先打开意识形态局势，核对分裂诉求和当前路线，勿套用普通叛乱的对策。','Open the ideological situation. Review demands and the active approach separately.'),
        (check('cvamen','<',0),'先补舒适度岗位并安排人手。普通叛乱可对照分发福利的预算。','Staff amenity jobs first. For a planetary revolt, check the relief budget.'),
        (check('cvjobs','>=',200),'失业达到 200，原版进度每月额外 +1。优先开放合适岗位，降到 200 以下。','At least 200 unemployed adds 1 monthly progress. Open suitable jobs to get below 200.'),
        (check('cvhousing','<',0),'先补住房或暂停迁入，再复核稳定度和失业。','Add housing or pause inward transfers. Recheck stability and unemployment.'),
        (p10eq('cvkind',6)+' '+check('cvrate','<=',0),'上月进度未上升。先核对现有对策能否持续供养。','Progress did not rise last month. Check whether current upkeep is sustainable.'),
        (check('cvarmy','<=',200),'可调入陆军，驻军实力超过 200 才开始有抑制项。另查不满来源。','Consider landing armies. The garrison term starts above 200 strength. Check grievances too.'),
        ('always = yes','核对人口权利、同化、净化及同星系其他低稳星球。','Review rights, assimilation, purging and other unstable colonies in this system.')])
    rows=[(p10eq('cvkind',0)+' '+p10eq('cvdrainc',0)+' '+p10eq('cvdrainu',0),'没有可定位的预警目标。周年检查要求稳定度低于 25、人口至少 1000 等条件。普通复查一般在首次检查后 300 至 359 天，文化冲击会延后。',
           'No warning target available. Annual screening requires stability below 25, at least 1,000 pops and other conditions. Normal recheck after 300–359 days. Culture shock delays it.')]
    rows.append((p10eq('cvkind',0)+' '+p10or(p10gt('cvdrainc'),p10gt('cvdrainu')),
                 '暂无可定位的预警目标，先稳住月收支。\\n\\n每月收支平衡还需消费品 [Root.sst_cvdrainc]、凝聚力 [Root.sst_cvdrainu]。核对生产岗位、生活标准和法令维护。\\n资源净流出本身不足以判定叛乱。',
                 'No warning target available. Check monthly deficits.\\n\\nBreak-even needs [Root.sst_cvdrainc] more goods and [Root.sst_cvdrainu] more unity per month. Review jobs, living standards and edict upkeep.\\nNet outflow alone does not predict revolt.'))
    for test,z,e in fixes:
        rows.append((p10gt('cvkind')+' '+test,data+z+'\\n\\n已开局势优先，其次看计时和起事条件。稳定度高于 40 有利回落。只供核对。',
                     info+e+'\\n\\nLive situations take priority. Stability above 40 helps reverse progress. Review only.'))
    cpage(1202,'内政 · 先处理的殖民地','Domestic risks · Priority colony',rows,w,[costs,overview,home,close])

    balance=('库存 / 月净额 / 维持现状 12 月后\\n消费品 [Root.sst_cvstockc] / [Root.sst_cvflowc] / [Root.sst_cvbasec]   凝聚力 [Root.sst_cvstocku] / [Root.sst_cvflowu] / [Root.sst_cvbaseu]\\n',
             'Stock / net / unchanged at month 12\\nGoods [Root.sst_cvstockc] / [Root.sst_cvflowc] / [Root.sst_cvbasec]   Unity [Root.sst_cvstocku] / [Root.sst_cvflowu] / [Root.sst_cvbaseu]\\n')
    rows=[(p10eq('cvcase',0),balance[0]+'\\n目标、对策未明或属于意识形态局势。请在原版局势面板核对费用，不套用行星叛乱费率。',
          balance[1]+'\\nUnknown target or approach, or ideological situation. Check the situation panel for its own costs.')]
    cases=[('假设新开一次普通叛乱对策','Hypothetical planetary revolt'),
           ('当前未干预','Current approach · No intervention'),
           ('当前分发福利','Current approach · Relief'),
           ('当前镇压','Current approach · Crackdown')]
    states=[('可维持','sustainable'),('消耗库存','uses stock'),('不足一年','under 12 mo')]
    for code,(title,eng) in enumerate(cases,1):
        for gestalt,zh,en in [('no','消费品 20','20 goods'),('yes','凝聚力 30','30 unity')]:
            for a,(z1,e1) in enumerate(states,1):
                for b,(z2,e2) in enumerate(states,1):
                    gate=' '.join([p10eq('cvcase',code),'is_gestalt = '+gestalt,
                                   p10eq('cvdiststate',a),p10eq('cvcrackstate',b)])
                    rows.append((gate,title+'\\n'+balance[0]+'\\n月净额 / 12 月后库存\\n分发福利（月耗'+zh+'）  [Root.sst_cvdistnet] / [Root.sst_cvdistend]  '+z1+
                        '\\n镇压（月耗凝聚力 30）  [Root.sst_cvcracknet] / [Root.sst_cvcrackend]  '+z2+
                        '\\n\\n按基础费率二选一，现行费用不重扣。镇压另查士兵贸易开销。未动联动预算。',
                        eng+'\\n'+balance[1]+'\\nMonthly net / stock after 12 months\\nRelief ('+en+'/mo)  [Root.sst_cvdistnet] / [Root.sst_cvdistend]  '+e1+
                        '\\nCrackdown (30 unity/mo)  [Root.sst_cvcracknet] / [Root.sst_cvcrackend]  '+e2+
                        '\\n\\nAlternatives at base rates. Active cost counted once. Check soldier trade upkeep. Joint plan unchanged.'))
    cpage(1203,'内政 · 对策供养预算','Domestic risks · Approach budgets',rows,w,[repair,overview,home,close])
