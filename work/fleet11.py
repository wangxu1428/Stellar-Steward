"""Compile reviewed formations and individual mobile hulls. No combat loop on the game tick."""
from battle import frame as _flframe, hit as _flhit, parts as _flparts, get as _flget

def _flguns(group):
    # Sustained fire at one size-1, 30% evasion target. All strike craft already deployed.
    for k in group:
        f=_flframe(k)
        for g in f.weapons:
            if g.pd:continue
            raw=(g.lo+g.hi)/2*(1+g.size)*_flhit(g.acc+f.acc,.30,g.track+f.tracking)
            if g.craft:
                src,ns=_flparts[g.key]
                raw*=_flget(src,'count',ns)/g.cd
            else:
                raw*=f.rate*(f.explosive if g.speed else 1)/(g.cd+(g.early+g.late)/2)
            yield g,raw

def _flprofile(group):
    guns=list(_flguns(group))
    def rates(shield,armor):
        a=b=c=0
        for g,z in guns:
            sp=g.sp if shield else 1
            ap=g.ap if armor else 1
            a+=z*(1-sp)*g.sm
            b+=z*sp*(1-ap)*g.am
            c+=z*sp*ap*g.hm
        return a,b,c
    def throughput(s,a):
        hp=[s,a,1000]
        elapsed=0
        for _ in range(3):
            d=rates(hp[0]>0,hp[1]>0)
            dt=min((v/x for v,x in zip(hp,d) if x>0 and v>0),default=0)
            if not dt:return 0
            elapsed+=dt
            hp=[max(0,v-x*dt) if v-x*dt>1e-7 else 0 for v,x in zip(hp,d)]
            if not hp[2]:return round(2000/elapsed,4)
        raise AssertionError(group)
    return [round(x,4) for x in (rates(True,False)[0],rates(False,True)[1],rates(False,False)[2])],[
        throughput(1000,0),throughput(0,1000),throughput(500,500)]

def _flcatalog():
    groups={};req={};rows=[];prof={}
    def append(team,samples):
        i=len(rows)+1
        groups[i]=list(team)
        req[i]=sorted({tech for k in team for tech in plans[k].req})
        assert len({plans[k].bio for k in team})==1
        assert all(set(plans[k].cost)<={'alloys','food','rare_crystals'} for k in team)
        prices=[round(sum(plans[k].cost.get(r,0) for k in team),3) for r in ('alloys','food','rare_crystals')]
        days=sum(_flframe(k).build for k in team)
        layers,prof[i]=_flprofile(team)
        stats=[-1]*4
        if samples:
            wins=[s['win'] for s in samples]
            stats=[min(wins),round(sum(wins)/len(wins),4),max(s['alloys'] for s in samples),max(s['food'] for s in samples)]
        rows.append([i,int(plans[team[0]].bio),len(team),*prices,int(days),len(req[i]),*layers,*stats])
    for names in [('incoming','point','direct'),('ambush','range','hard')]:
        for key,team in trials[names[0]][0].items():
            samples=[]
            for n in names:
                assert trials[n][0][key]==team
                rec=simdata[n][key]
                samples.extend([rec,rec['slow']])
            append(team,samples)
    for k in plans:
        if k!='pd':append([k],[])
    assert len(rows)==32 and SEEDS==32
    return rows,groups,req,prof

fleet11_rows,fleet11_groups,fleet11_req,fleet11_profiles=_flcatalog()
_flresources=('alloys','food','rare_crystals')
_flcostkeys=('alloys','food','crystals')
_flmodes=[('自动 · 按已知接触','Auto · known contacts'),('轻舰交战样本','Light engagements'),
          ('反巡洋交战样本','Anti-cruiser trials'),('单舰 · 重盾','Hull · shields'),
          ('单舰 · 重甲','Hull · armor'),('单舰 · 均衡','Hull · balanced')]

def _flmode():
    ed=known_enemy('extradimensional','extradimensional_2','extradimensional_3')
    sw=known_enemy('swarm')
    return [mathv('flmode',1),mathv('flauto',1),
            Cond(ed+' NOT = { '+sw+' }',mathv('flmode',3)),
            Cond(sw+' NOT = { '+ed+' }',mathv('flmode',4)),
            Cond('is_variable_set = ssw_flmode OR = { '+' '.join('check_variable = { which = ssw_flmode value = '+str(j)+' }' for j in range(1,6))+' }',
                 block([mathv('flmode','ssw_flmode'),mathv('flauto',0)]))]

def _flmodegate(i):
    return check('flmode','=',1 if i<=11 else 2) if i<=17 else check('flmode','>=',3)

def _flmath(row):
    i,bio,n,a,f,c,d,_,shield,armor,hull,wmin,wavg,la,lf=row
    gate=_flmodegate(i)+' '+' '.join(dict.fromkeys(branch(k) for k in fleet11_groups[i]))
    body=[mathv('flmiss',0)]
    body.extend(Cond('NOT = { has_technology = '+r+' }',inc('flmiss',1)) for r in fleet11_req[i])
    body.extend([mathv('flcost',a,('*','sst_plan_price_alloys'))])
    for p,r in [(f,'food'),(c,'rare_crystals')]:
        if p:body.extend([mathv('flpart',p,('*','sst_plan_price_'+r)),inc('flcost','sst_flpart')])
    largest=max(int(_flframe(k).build) for k in fleet11_groups[i])
    body.extend([mathv('flneed',d,('-','sst_flroom')),low('flneed'),
                 mathv('flline',largest,('-','sst_fllimit')),low('flline'),
                 Cond(check('flline','>','sst_flneed'),mathv('flneed','sst_flline')),mathv('flgap',0)])
    for r,k,p in zip(_flresources,_flcostkeys,[a,f,c]):
        body+=[mathv('flneed'+k,p,('-','sst_flpool'+k)),low('flneed'+k)]
        if p:body+=[mathv('flpart','sst_flneed'+k,('*','sst_plan_price_'+r)),inc('flgap','sst_flpart')]
    # A blocked alternative is diagnostic only. Favor fewer missing technologies, then less cash and yard shortfall.
    near='OR = { '+check('flnear','=',0)+' '+check('flmiss','<','sst_fltech')+' AND = { '+check('flmiss','=','sst_fltech')+' OR = { '+check('flgap','<','sst_flgapbest')+' AND = { '+check('flgap','=','sst_flgapbest')+' '+check('flneed','<','sst_flshort')+' } } } }'
    update=[mathv('flnear',i),mathv('fltech','sst_flmiss'),mathv('flgapbest','sst_flgap'),mathv('flshort','sst_flneed')]
    update.extend(mathv('fladd'+k,'sst_flneed'+k) for k in _flcostkeys)
    body.append(Cond(near,block(update)))
    ok=' '.join(check(k,'=',0) for k in ('flmiss','flgap','flneed','flblock'))+' '+check('flcost','>',0)
    if i<=17:
        # Worst of six trial sets first. One additional worst-case clear outranks the entire mean spread.
        score=[mathv('fltest',round(wmin*33+wavg,4)),mathv('flloss',la,('*','sst_plan_price_alloys')),
               mathv('flpart',lf,('*','sst_plan_price_food')),inc('flloss','sst_flpart')]
    else:
        s,b,g=fleet11_profiles[i]
        score=[mathv('fltest',g),Cond(check('flmode','=',3),mathv('fltest',s)),Cond(check('flmode','=',4),mathv('fltest',b)),
               mathv('flbase','sst_fltest'),mathv('fltest','sst_flbase',('*',1000),('/','sst_flcost')),mathv('flloss',0)]
    better='OR = { '+check('fltest','>','sst_flscore')+' AND = { '+check('fltest','=','sst_flscore')+' OR = { '+check('flloss','<','sst_fllossbest')+' AND = { '+check('flloss','=','sst_fllossbest')+' '+check('flcost','<','sst_flprice')+' } } } }'
    save=[mathv('flbest',i),mathv('flscore','sst_fltest'),mathv('flprice','sst_flcost'),mathv('fllossbest','sst_flloss')]
    body.append(Cond(ok,block([inc('flcount',1)]+score+[Cond(check('fltest','>',0)+' '+better,block(save))])))
    return Cond(gate,block(body))

def fleet11_calc():
    keys=['best','count','alloys','food','crystals','days','ships','score','tech','gapbest','short','near','price','lossbest','block','eta']
    w=_flmode()+[mathv('fl'+k,0) for k in keys]
    # Compare one extra order after the same chosen plan. Do not debit existing quarterly losses twice.
    for r,k in zip(_flresources,_flcostkeys):
        w.extend([mathv('fladd'+k,0),mathv('flpool'+k,'value:sst_stock_'+r),
                  Cond(check('flpool'+k,'>','sst_end_'+r),mathv('flpool'+k,'sst_end_'+r)),low('flpool'+k)])
    w.extend([mathv('flwindow','sst_plan_months'),Cond(check('jwar','=',1),mathv('flwindow',12)),
              mathv('flfree','sst_effective',('-','sst_ward')),low('flfree'),
              mathv('flroom','sst_flfree',('*','sst_flwindow'),('/',3)),floor('flroom'),
              mathv('fllimit','sst_factor',('*','sst_flwindow'),('*',30)),floor('fllimit'),
              Cond('OR = { '+' '.join(check(k,'>',0) for k in ('short','pissues','warx'))+' }',mathv('flblock',1))])
    w.extend(_flmath(row) for row in fleet11_rows)
    for row in fleet11_rows:
        i,bio,n,a,f,c,d=row[:7]
        largest=max(int(_flframe(k).build) for k in fleet11_groups[i])
        save=[mathv('fl'+k,v) for k,v in zip(('alloys','food','crystals','days','ships'),(a,f,c,d,n))]
        save.extend([mathv('fleta',d,('*',3),('/','sst_flfree')),ceil('fleta'),
                     mathv('flsingle',largest,('/','sst_factor'),('/',30)),ceil('flsingle'),
                     Cond(check('flsingle','>','sst_fleta'),mathv('fleta','sst_flsingle'))])
        w.append(Cond(check('flbest','=',i),block(save)))
    return w

def _flpages():
    hub=nav(711,'舰队增援 · 配装比较','Reinforcement comparison')
    detail=nav(712,'查看缺口和补舰预算','Readiness and budget')
    modes=nav(713,'选择敌情与任务','Choose a target')
    parent=B(701,'sst_joint_home')
    steps=joint11_inputs()+fleet11_calc()
    summary=[];shortage=[]
    budget=('\\n合金 [Root.sst_flalloys]　食物 [Root.sst_flfood]　水晶 [Root.sst_flcrystals]。需 [Root.sst_fldays] 槽日，至少 [Root.sst_fleta] 个月。\\n已扣方案支出，可负担 [Root.sst_flcount] 组。仅按基础造价，未计排队、维护和指挥上限。',
            '\\nAlloys [Root.sst_flalloys] · food [Root.sst_flfood] · crystals [Root.sst_flcrystals]. [Root.sst_fldays] slot-days, at least [Root.sst_fleta] months.\\n[Root.sst_flcount] affordable after the plan. Base costs. No queues, upkeep or command cap.')
    for row in fleet11_rows:
        i,bio,n,a,f,c,d,_,s,b,h,lo,avg,la,lf=row
        team=fleet11_groups[i]
        cn,en=labelteam(team),labelteam(team,True)
        if i<=17:
            ctx='反巡洋' if i>11 else '轻舰对抗'
            task='Cruiser' if i>11 else 'Light'
            zh=f'{ctx} · 六组各 32 场，清场最少 {lo}，平均 {avg:.1f}。最大组均战损 {la:g} 合金、{lf:g} 食物。样本不代表实战胜率。'
            eng=f'{task} · Six sets of 32. Min {lo}, mean {avg:.1f} clears. Highest mean losses {la:g} alloys, {lf:g} food. Samples only.'
        else:
            p,q,r=fleet11_profiles[i]
            zh=f'单舰 · 盾 / 甲 / 船体有效直伤 {s:.1f} / {b:.1f} / {h:.1f} 每日。计穿透后重盾、重甲、均衡靶等效每日 {p:.1f} / {q:.1f} / {r:.1f}。按单位造价比较。'
            eng=f'Hull · shield / armor / hull direct DPS {s:.1f} / {b:.1f} / {h:.1f}. Effective DPS vs shield, armor, balanced {p:.1f} / {q:.1f} / {r:.1f}. Ranked per cost.'
        summary.append((check('flbest','=',i),cn+'\\n'+zh+budget[0],en+'\\n'+eng+budget[1]))
        shortage.append((check('flnear','=',i)+' '+check('flbest','=',0),
            f'{cn}\\n总价 {a:g} 合金、{f:g} 食物、{c:g} 水晶、{d:g} 槽日。\\n还缺 [Root.sst_fltech] 项科技、[Root.sst_fladdalloys] 合金、[Root.sst_fladdfood] 食物、[Root.sst_fladdcrystals] 水晶、[Root.sst_flshort] 槽日。先看缺科技少的，再看资金和船坞。战损未核清或主方案有缺口会暂停推荐。',
            f'{en}\\nTotal {a:g} alloys, {f:g} food, {c:g} crystals, {d:g} slot-days.\\nNeed [Root.sst_fltech] techs, [Root.sst_fladdalloys] alloys, [Root.sst_fladdfood] food, [Root.sst_fladdcrystals] crystals, [Root.sst_flshort] slot-days. Fewest missing techs first. Unpriced losses or a plan deficit block orders.'))
    summary.append((check('flbest','=',0),'暂无有效增援建议。查看缺口、切换单舰任务，或先处理主方案赤字和未估价战损。','No supported positive result. Check gaps, try individual ships or resolve deficits and unpriced losses.'))
    shortage.extend([(check('flnear','=',0),'本国舰种或内容包不适用。请切换任务。','No compatible hull or DLC. Try another task.'),
        (check('flbest','>',0),
         '现货和方案期末余额取低，剩余预算为 [Root.sst_flpoolalloys] 合金、[Root.sst_flpoolfood] 食物、[Root.sst_flpoolcrystals] 水晶。\\n未来 [Root.sst_flwindow] 个月，扣除既定补舰后还有 [Root.sst_flroom] 槽日。新增编队约需 [Root.sst_flprice] 贸易等值，报价仅作比较。',
         'Lower of inventory and projected end balance. [Root.sst_flpoolalloys] alloys, [Root.sst_flpoolfood] food, [Root.sst_flpoolcrystals] crystals.\\n[Root.sst_flroom] slot-days over [Root.sst_flwindow] months after prior replacements. New order worth [Root.sst_flprice] trade at estimated prices.')])
    links=[]
    for k in plans:
        ids=[i for i,t in fleet11_groups.items() if k in t]
        if ids:links.append(B(preview[k],'sst_view_'+k,when='OR = { '+' '.join(check('flbest','=',i) for i in ids)+' }'))
    cpage(711,'舰队增援 · 备选编队','Reinforcements',summary,steps,links+[detail,modes,parent,close])
    cpage(712,'补舰与缺口','Readiness',shortage,steps,[hub,modes,B(301,'sst_nav_301'),parent,close])
    desc=[]
    for j,(cn,en) in enumerate(_flmodes[1:],1):
        desc.append((check('flmode','=',j),
         '当前采用'+cn+'。自动按已接触的异次元或索林选择重盾或重甲，两者都有或都没有则用轻舰样本。未读取敌舰实际装备。\\n交战按最差清场次数、平均清场次数和补舰费排序。单舰靶总耐久 2000，船体 1000，闪避 30%，无硬化、拦截或射程限制。战时看一年，平时看方案期限。只保存任务选择。',
         'Active · '+en+'. Auto selects shields or armor for known Unbidden or Scourge, else light trials. No live loadouts.\\nTrials rank worst clears then average and replacement costs. Single hulls face 2,000 HP including 1,000 hull, 30% evasion, no hardening, interception or range limits. War uses one year. Only the preference is saved.'))
    opts=[B(711,L('sst_flpick_'+str(i),*pair),'set_variable = { which = ssw_flmode value = '+str(i)+' }') for i,pair in enumerate(_flmodes)]
    cpage(713,'选择敌情与任务','Target profile',desc,_flmode(),opts+[hub,parent,close])
_flpages()
