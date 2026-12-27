"""Emit only native country_event logic. Do not put any combat loop on a game tick."""
from battle import read_results,trials,SEEDS,DAYS
from collections import Counter
simdata=read_results()
fleetpage(226,'护卫舰 · 换装方向','Corvette alternatives',(
    '对方导弹多，先看截弹。对方有密集点防，先看直射。遇到硬化前，才考虑部分穿透。炮击导弹能否保住射程优势取决于接敌位置、速度和可退空间。\\n这四款是从基础船型独立推演出的对照方案。',
    'Consider point defense against missiles or direct fire against heavy PD. Check hardening before using partial bypass. Kiting depends on speed, opening range and available space.'),[],
    [link(k) for k in ('screen','gun','phase','kite')]+[duels,fleetback,close])
def resources(r,name):
    return [mathv(name,'value:sst_stock_'+r),mathv('six','value:sst_in_six_'+r),
            Cond(check('six','<','sst_'+name),mathv(name,'sst_six')),low(name)]
# Exact unbounded knapsack for the three reviewed missile tiers only. Bound the
# cheaper counts by replacements that cost no more and strictly improve damage.
prices=[int(plans['m'+str(i)].cost['alloys']) for i in range(1,4)]
points=[int(2*volley(i,0,0)) for i in range(1,4)]
assert prices==[110,125,154] and points==[120,159,210]
for smaller,larger,a,b in [(0,1,5,4),(0,2,3,2),(1,2,5,4)]:
    assert a*prices[smaller]>=b*prices[larger] and a*points[smaller]<b*points[larger]
mixcalc=resources('alloys','pool')+['floor_variable = sst_pool']+[mathv(k,0) for k in ['score','count1','count2','count3','spent','pure']]
for i in range(3):
    mixcalc.append(mathv('u'+str(i),0))
    mixcalc.append(Cond(unlock('m'+str(i+1)),mathv('u'+str(i),1)))
# Try each highest tier separately. This works even with gaps in the tech tree.
for hi in range(3):
    for a in range([1,5,3][hi]):
        for b in range(5 if hi==2 else 1):
            cost=a*prices[0]+b*prices[1]
            score=a*points[0]+b*points[1]
            tests=[check('u'+str(hi),'=',1),check('pool','>=',cost)]
            if a:tests.append(check('u0','=',1))
            if b:tests.append(check('u1','=',1))
            candidate=[mathv('fill','sst_pool',('-',cost),('/',prices[hi])),'floor_variable = sst_fill',
                 mathv('trial','sst_fill',('*',points[hi]),('+',score)),
                 mathv('price','sst_fill',('*',prices[hi]),('+',cost))]
            if a+b==0:candidate.append(Cond(check('trial','>','sst_pure'),mathv('pure','sst_trial')))
            result=[mathv('score','sst_trial'),mathv('spent','sst_price')]
            result.extend(mathv('count'+str(j+1),'sst_fill' if hi==j else n) for j,n in enumerate((a,b,0)))
            better='OR = { '+check('trial','>','sst_score')+' AND = { '+check('trial','=','sst_score')+' '+check('price','<','sst_spent')+' } }'
            candidate.append(Cond(better,block(result)))
            mixcalc.append(Cond(' '.join(tests),block(candidate)))
mixcalc.extend([mathv('left','sst_pool',('-','sst_spent')),mathv('impact','sst_score',('*',.325)),rd('impact',2),
    mathv('plus','sst_score',('-','sst_pure'),('*',.325)),rd('plus',2)])
fleetpage(227,'蜂拥导弹 · 混编齐射','Mixed missile volley',match_group([
    (check('score','=',0),'当前没有能负担的已解锁导弹护卫。先核对科技或半年物资缺口。','No eligible, affordable missile corvette. Check tech or current deficits.'),
    ('always = yes','§G一级 [Root.sst_count1] 艘　二级 [Root.sst_count2] 艘　三级 [Root.sst_count3] 艘§!\\n半年预留后预算 [Root.sst_pool]，使用 [Root.sst_spent]，剩余 [Root.sst_left] 合金。\\n整队单轮期望 [Root.sst_impact]，比最佳纯编多 [Root.sst_plus]。\\n\\n目标闪避 60%，无点防。仅优化单轮基础伤害，未计指挥上限、维护、加成、航程与战损。遇到点防请看交战推演。',
     'T1 [Root.sst_count1]   T2 [Root.sst_count2]   T3 [Root.sst_count3]\\nAvailable [Root.sst_pool] after reserves. Cost [Root.sst_spent], left [Root.sst_left].\\nExpected volley [Root.sst_impact], gain [Root.sst_plus] over best single tier.\\n60% evasion, no PD, buffs, command cap, travel, upkeep or losses. See the battle lab for counters.')]),mixcalc,[link('m1'),link('m2'),link('m3'),ms,duels,close])
# Prefer a higher worst-case number of clears, then fewer losses, then cheaper replacement.
def merit(rec):
    alt=rec['slow']
    return (-min(rec['win'],alt['win']),max(rec['loss'],alt['loss']),
       max(rec['alloys'],alt['alloys']),max(rec['food'],alt['food']),
       -min(rec['dead1'],alt['dead1']),rec['cost']['alloys'],rec['cost']['food'])
def labelteam(group,en=False):
    return ' + '.join(str(n)+'×'+(plans[k].title if en else plans[k].label) for k,n in Counter(group).items())
scenario_names=[
    ('迎击六艘蜂拥导弹护卫','Six swarm corvettes'),
    ('突破六艘哨戒截弹护卫','Six PD corvettes'),
    ('对付六艘近程直射护卫','Six gunboats'),
    ('近距伏击巡洋 · 20','Ambush cruiser · 20'),
    ('远距追击巡洋 · 120','Chase cruiser · 120'),
    ('追击盾甲各硬化 50% 的巡洋','Chase hardened cruiser')]
pages={n:231+j for j,n in enumerate(trials)}
def route(n):return nav(pages[n],*scenario_names[list(trials).index(n)])
light=nav(237,'护卫与颚蚁 · 选择对手','Small ships · Opponent')
big=nav(238,'对巡洋舰 · 选择距离与硬化','Cruiser · Range and hardening')
helpbtn=nav(239,'推演假设与限制','Model assumptions')
fleetpage(230,'交战推演 · 先选任务','Battle lab',(
    '每支测试编队各跑两组，每组 32 场。两组分别按全速和半速后撤。先看较差一组能清场几次，再比较失利和补舰花费。\\n\\n按本国科技、船型与半年缺口筛选可用编队。战况来自预先推演，不会读取敌舰配件或下达命令。\\n§Y测试局清场次数不等于实战胜率。§!',
    '32 trials per formation at full and half backoff speed. Rank by worst clear count, then losses and replacement cost.\\nFiltered against current tech, ship type and six-month reserves. Precomputed samples only. No enemy loadout access or orders. Counts are not live win rates.'),[],[light,big,nav(301,'战争经济 · 补舰与托管','War economy'),mixed,escorts,helpbtn,fleetback,close])
fleetpage(237,'护卫与颚蚁 · 预设敌情','Small-ship targets',(
    '双方距离 120。常规舰每队最多花 660 合金，测试九种编成。生物舰单独比较两种五艘成长体编队，分别核算食物与合金。\\n选择与实际对手最接近的一组。',
    'Initial distance 120. Nine conventional wings costing at most 660 alloys. Bioships compare two separate five-mauler wings with food and alloy costs. Choose the closest threat.'),[],[route(n) for n in list(trials)[:3]]+[bi,duels,close])
fleetpage(238,'大型目标 · 同一艘巡洋舰','One cruiser, different conditions',(
    '对手为配四盾四甲、侦察机、双高射炮和一门大型质量加速炮的测试巡洋。常规编队上限 1100 合金。\\n距离 20 假定已成功近身。后两组距离均为 120，仅最后一组增加盾甲硬化。未模拟隐形被发现的过程。',
    'Test cruiser with four shields, four armor, scouts, dual flak and one large driver. Regular wings up to 1100 alloys.\\n20 assumes a successful approach. Both long cases start at 120. Only the last adds hardening. No cloak detection model.'),[],[route(n) for n in list(trials)[3:]]+[duels,close])
fleetpage(239,'怎样读推演','Reading the lab',(
    '120 模型日内我方仍在场且对方全灭或脱离，计为清场。双方都在或同时离场计未决。被击毁才算补舰，脱离单列。\\n按一维距离、武器前摇和冷却、命中与追踪、弹道、拦截、盾甲硬化和一次脱离机会近似。省略三维走位、领袖、科技加成、再生、维修与紧急跃迁。\\n固定样本只比较所选敌情，未覆盖的舰型仍可看图纸。',
    'A clear requires survivors and no active enemy by day 120. Both or neither side standing is unresolved. Disengagement is separate from replacement.\\nOne-axis motion, weapon cycles, hit checks, flight, interception, layers and one escape attempt. No leaders, empire bonuses, regen, repair or emergency jump. Test formations only.'),[],[light,big,duels,close])
def teamtech(group):
    return ' '.join(dict.fromkeys([branch(k) for k in group]+['has_technology = '+t for k in group for t in plans[k].req]))
def formatcost(rec,en=False):
    a=rec['cost']['alloys'];f=rec['cost']['food']
    return f'£alloys£ {a:g}'+(f'  £food£ {f:g}' if f else '')
ranked_teams={}
for scenario,pid in pages.items():
    chart=simdata[scenario]
    combos=trials[scenario][0]
    ranked_teams[scenario]=shortlist=sorted(chart,key=lambda key:merit(chart[key]))
    steps=resources('alloys','metal')+resources('food','meals')
    steps+=[mathv('pick',0),mathv('available',0),mathv('eligible',0),mathv('need',0),mathv('supply',0),mathv('months',0),
        mathv('income','value:sst_flow_alloys'),mathv('harvest','value:sst_flow_food')]
    choices=[];buttons={};waropts=[]
    for idx,k in enumerate(shortlist,1):
        rec=chart[k];alt=rec['slow'];group=combos[k]
        a=rec['cost']['alloys'];f=rec['cost']['food']
        # Use the larger of the two modeled mean replacement bills.
        repl=math.ceil(max(rec['alloys'],alt['alloys']))
        eat=math.ceil(max(rec['food'],alt['food']))
        days=math.ceil(max(rec['yard'],alt['yard']))
        ships=math.ceil(max(rec['dead0'],alt['dead0']))
        assert all(not plans[t].cost.get('rare_crystals') for t in group)
        prices=amounts(repl,eat,0,days,ships,int(ships>0 and any(t.startswith('c') for t in group)))
        waropts.append(B(301,L('sst_set_battle','按每季一战推演并联动托管','Use one battle per quarter'),policy(prices,4),check('pick','=',idx)))
        win=min(rec['win'],alt['win'])
        body=['change_variable = { which = sst_eligible value = 1 }',
              Cond(check('metal','>=',a)+' '+check('meals','>=',f),block([
                  'change_variable = { which = sst_available value = 1 }',
                  Cond(check('pick','=',0),block([mathv('pick',idx),mathv('need',repl),mathv('supply',eat)]))]))]
        steps.append(Cond(teamtech(group),block(body)))
        for g in dict.fromkeys(group):buttons.setdefault(g,[]).append(idx)
        caution='§H两组对后撤速度敏感。§!' if abs(rec['win']-alt['win'])>=8 else ''
        caution_en='Sensitive to retreat speed. ' if caution else ''
        z=('§Y清场不稳，暂缓强攻§!' if win<=SEEDS//2 else '§G候选§!')+'　'+labelteam(group)+'\\n'
        e=('Risky. Consider waiting. ' if win<=SEEDS//2 else 'Candidate   ')+labelteam(group,True)+'\\n'
        z+=formatcost(rec)+f'　可负担 [Root.sst_available] 组\\n全速 / 半速后撤，各 {SEEDS} 场\\n清场 {rec["win"]} / {alt["win"]}　失利 {rec["loss"]} / {alt["loss"]}　未决 {rec["draw"]} / {alt["draw"]}\\n'
        e+=formatcost(rec)+f'   [Root.sst_available] affordable wings\\nFull / half backoff, {SEEDS} each\\nClear {rec["win"]}/{alt["win"]}  Loss {rec["loss"]}/{alt["loss"]}  Open {rec["draw"]}/{alt["draw"]}\\n'
        z+=f'我方均损 {rec["dead0"]} / {alt["dead0"]}　脱离 {rec["exit0"]} / {alt["exit0"]}\\n敌方均损 {rec["dead1"]} / {alt["dead1"]}　脱离 {rec["exit1"]} / {alt["exit1"]}\\n'
        e+=f'Own kills suffered {rec["dead0"]}/{alt["dead0"]}  Escaped {rec["exit0"]}/{alt["exit0"]}\\nEnemy lost {rec["dead1"]}/{alt["dead1"]}  Escaped {rec["exit1"]}/{alt["exit1"]}\\n'
        more=f' + {eat} 食物' if eat else ''
        money=f' + {eat} food' if eat else ''
        z+=f'较高均损补舰 {repl} 合金{more}　净产补回 [Root.sst_months] 月（−1 表示不足）\\n'+caution
        e+=f'Higher mean bill {repl} alloys{money}. Net output recovery [Root.sst_months] mo (-1 if insufficient). '+caution_en
        choices.append((check('pick','=',idx),z,e))
    for r,q in [('income','need'),('harvest','supply')]:
        steps.append(Cond(check(q,'>',0)+' '+check('months','>=',0),Cond(check(r,'>',0),
           block([mathv('time','sst_'+q,('/','sst_'+r)),'ceiling_variable = sst_time',Cond(check('time','>','sst_months'),mathv('months','sst_time'))]),mathv('months',-1))))
    choices.extend([(check('pick','=',0)+' '+check('eligible','>',0),
        '科技与船型可配 [Root.sst_eligible] 组。预留半年后只有 [Root.sst_metal] 合金和 [Root.sst_meals] 食物，暂时凑不齐测试编队。可看单舰或按实际预算算混编。',
        '[Root.sst_eligible] eligible teams. [Root.sst_metal] alloys and [Root.sst_meals] food after reserves cannot fund a full wing. Inspect individual plans or mixed volleys.'),
        (check('eligible','=',0),'本局船型或科技未匹配此组测试。可从图纸预览查看缺项。兽群和特殊舰可看战术建议。','Ship category or technology not covered here. Preview requirements or consult special tactics.')])
    opts=[B(preview[k],'sst_view_'+k,when='OR = { '+' '.join(check('pick','=',i) for i in ids)+' }') for k,ids in buttons.items()]
    opts+=waropts
    opts+=[nav(pid+9,'查看同场对照与补舰时间','Compare wings and yard time'),B(227,'sst_nav_227',when=check('pick','=',0)+' uses_standard_ship_sizes = yes'),light if pid<=233 else big,duels,fleetback,close]
    fleetpage(pid,*scenario_names[pid-231],choices,steps,opts)
    comparisons=[]
    for isbio in ([True,False] if pid<=233 else [False]):
        rows=[k for k in shortlist if plans[combos[k][0]].bio==isbio][:5]
        z='固定样本，含未解锁方案。全速 / 半速各 32 场。\\n编队　清场次数　较高平均补舰船坞日\\n'
        e='Includes locked teams. Full / half speed, 32 trials each.\\nWing   clears   higher mean yard-days\\n'
        for k in rows:
            rec=chart[k];alt=rec['slow']
            tail=f'   {rec["win"]}/{alt["win"]}   {math.ceil(max(rec["yard"],alt["yard"]))}\\n'
            z+=labelteam(combos[k])+tail
            e+=labelteam(combos[k],True)+tail
        z+='单船坞基础工时，不含排队、维修和增益。'
        e+='One base yard. No queue, repairs or modifiers.'
        comparisons.append(('country_uses_bio_ships = yes' if isbio else 'always = yes',z,e))
    fleetpage(pid+9,'同场对照 · 前五组以内','Same scenario · Up to five wings',match_group(comparisons),[],
              [route(scenario),escorts if pid<=233 else cl,helpbtn,duels,close])
