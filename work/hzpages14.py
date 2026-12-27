def joint14_init():
    titles=[
        ('24 个月联动推演','24-month plan'),
        ('① 现有岗位与人手','1 · Open jobs and workers'),
        ('② 施工或迁移','2 · Construction or resettlement'),
        ('③ 舰型、付款与归队','3 · Ships, payment and arrival'),
        ('④ 月买量与贸易余额','4 · Monthly buys and trade'),
        ('首个缺口与应对','First shortfall and remedies'),
        ('调整期限、船坞与市场假设','Timing, capacity and market settings')]
    home,jobs,build,fleet,market,gap,prefs=[nav(i,*pair) for i,pair in enumerate(titles,1001)]
    work=joint14_calc()
    blocked=(p10gt('hzblock'),'§Y战损资料不足§!\\n缺少可计价的损失或补舰工时。请先核对战损情景，再重算。和平推演可选仅按日常收支。当前没有可供核对的方案。',
             '§YLoss data incomplete§!\\nMissing replacement cost or work time. Review the loss scenario and recalculate. For peacetime choose No new losses. No plan evaluated.')
    good=p10eq('hzblock',0)+' '+p10eq('hzok',1)+' '
    bad=p10eq('hzblock',0)+' '+p10eq('hzok',0)+' '
    failed=(bad,'§R仅供诊断§!\\n没有组合能通过 24 个月的资金检查。请先看首个缺口，再考虑调整方案。',
            '§RDiagnostics only§!\\nNo combination clears the 24-month budget. Check the first shortfall before committing resources.')
    losses=B(304,'sst_nav_304',when=p10gt('hzblock'))
    def page(number,rows,links,display=()):
        cpage(number,*titles[number-1001],[blocked]+rows,work+list(display),[losses]+links+[close])

    # One winning combination. The displayed candidates are mutually exclusive,
    # and a rejected trial must never expose its targets as suggested orders.
    intro=[
        (p10gt('hzrole'),'先核对现岗能否安置 100 人。','Check one open job for 100 people first.'),
        (p10eq('hzbuild',7),'先核对跨星迁移费用和目的地空岗。','Check the transfer fee and target job first.'),
        (p10gt('hzbuild'),'先核对目标星的施工槽和首笔矿物。','Check the building site and initial mineral cost first.'),
        (p10gt('hzyard'),'先核对舰型、付款时间和船坞队列。','Check the hulls, payment date and yard queue first.'),
        (p10gt('hzorders'),'先核对月买量和首月预付贸易。','Check monthly buys and the first trade prepayment.'),
        ('always = yes','本轮无需追加用工、工程、造舰或月买。','No extra jobs, projects, ships or buys selected.')]
    z='\\n\\n通过预算 [Root.sst_hzpass] / [Root.sst_hztry] 组，含新舰 [Root.sst_hzshipfit] 组。\\n合金最低 / 期末   [Root.sst_hzmin_alloys] / [Root.sst_hzend_alloys]\\n贸易最低 / 期末   [Root.sst_hzmin_trade] / [Root.sst_hzend_trade]\\n\\n有增援需求时优先按期归队，再比期末资源价值。每页重算，需手动确认。'
    e='\\n\\nFunded [Root.sst_hzpass] / [Root.sst_hztry], including [Root.sst_hzshipfit] with ships.\\nAlloys low / end   [Root.sst_hzmin_alloys] / [Root.sst_hzend_alloys]\\nTrade low / end   [Root.sst_hzmin_trade] / [Root.sst_hzend_trade]\\n\\nIf needed, favor timely reinforcements before resource value. Each page recalculates. Manual actions only.'
    page(1001,[failed]+[(good+t,'§G预算通过§!  '+a+z,'§GFunded§!  '+b+e) for t,a,b in match_group(intro)],
         [jobs,build,fleet,market,gap,prefs,B(1101,'sst_nav_1101'),B(1201,'sst_nav_1201'),B(701,'sst_joint_home')])

    z='\\n\\n各类现岗最多可接纳的百人组\\n冶金 [Root.sst_laopena]   采矿 [Root.sst_laopenm]   农业 [Root.sst_laopenf]   发电 [Root.sst_laopene]\\n人选可能重叠，不能相加。本轮最多安排一组，按基础配方从首月计产。'
    e='\\n\\nEligible teams of 100 per role\\nForge [Root.sst_laopena]   Mine [Root.sst_laopenm]   Farm [Root.sst_laopenf]   Power [Root.sst_laopene]\\nCandidates overlap. Do not add these counts. At most one team, base rates from month 1.'
    rows=[failed,(good+p10eq('hzrole',0),'本轮未选本地现岗。'+z,'No local reassignment selected.'+e)]
    for number,k in enumerate(_HZ_ROLES[1:],1):
        site='§Y[event_target:sst_laopen'+k+'_site.GetName]§!\\n'
        a,b=LA14_OPEN_LABELS[k]
        gate=good+p10eq('hzrole',number)+' '
        if k=='a':
            for flag,raw in (('yes','food'),('no','minerals')):
                zh,en=_HZ_RES[raw]
                rows.append((gate+'is_catalytic_empire = '+flag,site+a+' · 100 人\\n每月消耗'+zh+' [Root.sst_pb]，产合金 [Root.sst_py]。'+z,
                             site+b+' · 100 people\\nMonthly input [Root.sst_pb] '+en+', output [Root.sst_py] alloys.'+e))
        else:
            zh,en=_HZ_RES[_wlres[k]]
            rate='[Root.sst_wly'+k+']'
            rows.append((gate,site+a+' · 100 人\\n每月增产'+zh+' '+rate+'。'+z,
                         site+b+' · 100 people\\nMonthly output '+rate+' '+en+'.'+e))
    page(1002,rows,[build,gap,home])

    rows=[failed,(good+p10eq('hzbuild',0),'未选施工或迁移。因在建跳过 [Root.sst_labusy] 颗候选星。\\n\\n施工只计独立人手。迁移和施工二选一。',
                   'No construction or transfer selected. [Root.sst_labusy] eligible worlds skipped due to construction.\\n\\nProjects need separate workers. A transfer and a project cannot be combined.')]
    for i,(a,b) in LA14_BUILD_LABELS.items():
        first='§Y[event_target:sst_la'+str(i)+'_site.GetName]§! · '
        z=first+a+'\\n现在付矿物 [Root.sst_hzc1]，第 [Root.sst_hzm1] 月完成，安排 [Root.sst_hzn1] 组。'
        e=first+b+'\\nPay [Root.sst_hzc1] minerals now. Finish month [Root.sst_hzm1], staff [Root.sst_hzn1] teams.'
        if len(_la14_sequences[i])==2:
            z+='\\n届时再付矿物 [Root.sst_hzc2]，第 [Root.sst_hzm2] 月完成，再安排 [Root.sst_hzn2] 组。'
            e+='\\nThen pay [Root.sst_hzc2] minerals. Finish month [Root.sst_hzm2], add [Root.sst_hzn2] teams.'
        rows.append((good+p10eq('hzbuild',i),z+'\\n\\n每组 100 人，完工次月计产。请核对区划、分区空槽和实际工期。',
                     e+'\\n\\n100 per team. Output starts the month after completion. Verify district, zone slots and timing.'))
    pair='§Y[event_target:sst_mvfrom.GetName]§! → §Y[event_target:sst_mvto.GetName]§!\\n'
    rows.append((good+p10eq('hzbuild',7),pair+'手动迁移 100 人补冶金岗。\\n预付能量 [Root.sst_mve]、凝聚力 [Root.sst_mvu]。从第 1 月计产。请在迁移界面复核资格和费用。',
                 pair+'Manual transfer of 100 people to alloy jobs.\\nUpfront energy [Root.sst_mve], unity [Root.sst_mvu]. Output from month 1. Confirm eligibility and cost in the resettlement screen.'))
    page(1003,rows,[fleet,gap,home])

    lanes='\\n船坞 [Root.sst_yrslots]，补损需 [Root.sst_yrreserved]，可用 [Root.sst_yrfree]。'
    yards='\\nYards [Root.sst_yrslots], replacements need [Root.sst_yrreserved], free [Root.sst_yrfree].'
    empty=good+p10eq('hzyard',0)+' '
    rows=[failed,(empty+p10eq('hzwant',0),'本轮未指定增援需求。'+lanes,'No reinforcement demand selected.'+yards)]
    for i,(a,b) in YR14_REASONS.items():
        if i==0:a,b='工期可行，预算未通过','Fits the schedule but not the budget'
        rows.append((empty+p10gt('hzwant')+' '+p10eq('yr1_why',i),'未选增援。首选方案 · '+a+'。'+lanes+'\\n请核对船坞队列、指挥余量和归队期限。',
                     'No reinforcement selected. Primary plan · '+b+'.'+yards+'\\nReview queue, command room and deadline.'))
    for i,group in fleet11_groups.items():
        when=good+p10gt('hzyard')+' '+p10eq('hzid',i)
        rows.append((when,'§Y'+labelteam(group)+'§!\\n第 [Root.sst_hzpay] 月付款（0 为现在），预计第 [Root.sst_hzarrival] 天归队。\\n合金 [Root.sst_hzshipa]   食物 [Root.sst_hzshipf]   水晶 [Root.sst_hzshipc]'+lanes+
                     '\\n排队 / 建造 / 航行（天） [Root.sst_hzqueue] / [Root.sst_hzviewduration] / [Root.sst_hztravel]，限 [Root.sst_hzdeadline] 月。\\n指挥需求 / 余量 [Root.sst_hzviewneed] / [Root.sst_hzroom]（0 不筛选）。\\n舰容 [Root.sst_yrused] / [Root.sst_yrcap]，预计超出 [Root.sst_hzover]（上限为 0 时未知）。另核对维护费。',
                     '§Y'+labelteam(group,True)+'§!\\nPay month [Root.sst_hzpay] (0 now), arrive day [Root.sst_hzarrival].\\nAlloys [Root.sst_hzshipa]   Food [Root.sst_hzshipf]   Crystals [Root.sst_hzshipc]'+yards+
                     '\\nQueue / build / transit (days) [Root.sst_hzqueue] / [Root.sst_hzviewduration] / [Root.sst_hztravel], deadline [Root.sst_hzdeadline] mo.\\nCommand need / room [Root.sst_hzviewneed] / [Root.sst_hzroom] (0 unchecked).\\nNaval use [Root.sst_yrused] / [Root.sst_yrcap], excess [Root.sst_hzover] (unknown if cap 0). Check upkeep.'))
    designs=[]
    for key,target in preview.items():
        ids=[p10eq('hzid',i) for i,group in fleet11_groups.items() if key in group]
        if ids:designs.append(B(target,'sst_view_'+key,when=good+p10gt('hzyard')+' '+p10or(*ids)))
    timing=[mathv('hzview'+k,0) for k in ('duration','need')]
    for yard in (1,2):
        timing.append(Cond(p10eq('hzyard',yard),block([mathv('hzview'+k,'sst_yr'+str(yard)+'_'+k)
                                                     for k in ('duration','need')])))
    page(1004,rows,designs+[market,prefs,gap,home],timing)

    def basket(lang):
        items=[_HZ_RES[r][lang]+' [Root.sst_hzneed_'+r+']/[Root.sst_hzbuy_'+r+']' for r in FLOW14_CAP]
        return '\\n'.join('   '.join(items[j:j+3]) for j in range(0,len(items),3))
    z='每月需要量 / 试算买量\\n'+basket(0)+'\\n\\n每月先付贸易 [Root.sst_hzbill]，现有 [Root.sst_qstock_trade]。\\n最低 [Root.sst_hzmin_trade]，期末 [Root.sst_hzend_trade]。\\n按当前报价连买 24 月，不计卖出。价格会变，请逐月复核。'
    e='Monthly need / modeled buy\\n'+basket(1)+'\\n\\nPrepay [Root.sst_hzbill] trade monthly. Current [Root.sst_qstock_trade], low [Root.sst_hzmin_trade], end [Root.sst_hzend_trade].\\n24 months at current quotes. No sales. Prices can change. Recheck monthly.'
    page(1005,[(good,z,e),(bad,'§R仅供诊断，暂勿下单。§!\\n'+z,'§RDiagnostic only. Hold orders.§!\\n'+e)],[gap,prefs,home])

    remedies={
        1:('先攒够首付。月买不能抵扣今天的支出。','Save the upfront cost first. Monthly buys arrive later.'),
        2:('先减少支出或提高本地产出。','Reduce spending or raise domestic output.'),
        3:('可在设置里试算月买，或先补产能。','Model monthly buys in settings or raise output.'),
        4:('核对市场准入和报价，优先补本地产能。','Check market access and quote. Favor domestic output.'),
        5:('月买试算受限，先补本地产能或推迟支出。','Modeled buys are capped. Raise output or delay expenses.'),
        6:('月买先于当月收入扣款，请多留贸易或减少月买。','Orders precede income. Keep more trade or cut buys.'),
        8:('减少持续支出，核对贸易月收入。','Trim recurring costs and check monthly trade.')}
    rows=[(good,'24 个月内未发现资金缺口。\\n\\n首付在第 0 月，之后每月先付买单，每季扣补损。请另核对库存上限、价格和新增舰船维护费。',
           'No budget shortfall in 24 months.\\n\\nUpfront costs at month 0, buys before monthly income, losses every quarter. Check storage caps, prices and new ship upkeep separately.'),
          (bad+p10eq('hzwhy',7),FLOW14_REASONS[7][0]+'，无法定位缺口。请核对工期。',FLOW14_REASONS[7][1]+'. Check timing. No shortfall date available.')]
    for index,r in enumerate(FLOW14_RES,1):
        reasons=(1,6,8) if r=='trade' else (1,2) if r not in FLOW14_CAP else (1,3,4,5)
        for reason in reasons:
            a,b=FLOW14_REASONS[reason]
            zh,en=remedies[reason]
            when=bad+p10eq('hzresource',index)+' '+p10eq('hzwhy',reason)
            bal='[Root.sst_hzmin_'+r+'] / [Root.sst_hzend_'+r+']'
            rows.append((when,'§R仅供诊断§!  '+a+'\\n第 [Root.sst_hzmonth] 月（0 为现在）缺'+_HZ_RES[r][0]+' [Root.sst_hzgap]。\\n最低 / 期末   '+bal+'\\n\\n'+zh,
                         '§RDiagnostic only§!  '+b+'\\nMonth [Root.sst_hzmonth] (0 now), short [Root.sst_hzgap] '+_HZ_RES[r][1]+'.\\nLow / end   '+bal+'\\n\\n'+en))
    page(1006,rows,[market,prefs,home])

    labels={'deadline':('归队期限（月）','Arrival deadline (mo)'),'queue':('排队（天）','Queue (days)'),
            'travel':('航行（天）','Transit (days)'),'room':('指挥余量','Command room'),'market':('试算月买','Model buys')}
    buttons=[]
    def setting(key,value,lang):
        if key=='market':return (('关','off'),('开','on'))[value][lang]
        if key=='room' and not value:return ('不筛选','unchecked')[lang]
        return str(value)
    for key,choices in _HZ_PREFS.items():
        for n,v in enumerate(choices):
            nxt=choices[(n+1)%len(choices)]
            caption=[title+'  '+setting(key,v,l)+' → '+setting(key,nxt,l) for l,title in enumerate(labels[key])]
            buttons.append(B(1007,L('sst_hz_'+key+'_'+str(v),*caption),
                        'set_variable = { which = ssw_hz'+key+' value = '+str(nxt)+' }',p10eq('hz'+key,v)))
    buttons.append(B(1007,L('sst_hz_defaults','恢复这五项默认值','Reset these five settings'),
                     ' '.join('clear_variable = ssw_hz'+key for key in _HZ_PREFS)))
    cpage(1007,*titles[-1],('点击切换到箭头右侧的值。返回总览重算。\\n\\n排队、航行和指挥余量由你估计。指挥余量为 0 时不筛选。归队期限只约束增援，预算始终推演 24 个月。\\n只保存推演偏好，不会下单、开工或迁移。',
          'Click to cycle to the value on the right. Return to recalculate.\\n\\nEstimate queue, transit and command room manually. Zero room skips this check. Arrival deadlines apply to reinforcements only. Budget horizon stays at 24 months.\\nPreferences only. No orders, construction or transfers.'),
          hz14_prefs(),buttons+[home,close])
