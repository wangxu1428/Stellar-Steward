"""Native war ledger, solvency, yard capacity and Mega Shipyard planning."""
emit('common/on_actions/sst_war.txt','''on_ship_destroyed_victim = { events = { sstew.401 } }
on_monthly_pulse_country = { events = { sstew.402 } }''')
def counter_event(num,trigger,body):
    return f'''country_event = {{
    id = sstew.{num}
    hide_window = yes
    is_triggered_only = yes
    trigger = {{ is_ai = no {trigger} }}
    immediate = {{
        {body}
    }}
}}'''
def addloss(p):
    return block([bind(j,p,'change') for j in ('now','live')])
init=block([bind(j,amounts(n=0)) for j in ('now','last','live')])
unknown=amounts(n=0,x=1)
dispatch=addloss(unknown)
for size,rate in reversed(fleetprices.items()):
    dispatch=Cond('fromfrom = { is_ship_size = '+size+' }',addloss(rate),dispatch)
ledger=counter_event(401,'fromfrom = { OR = { is_ship_class = shipclass_military is_ship_class = shipclass_military_special } }',
    Cond('NOT = { is_variable_set = ssw_tracking }','set_variable = { which = ssw_tracking value = 1 } '+init)+'\n'+dispatch)
def refs(bucket):return {k:'ssw_'+bucket+'_'+k for k in warfields}
# At every boundary the oldest open bucket is discarded. Only now and last survive.
ledger+='\n'+counter_event(402,'is_variable_set = ssw_tracking',block([
    bind('live',refs('last')),bind('live',refs('now'),'change'),
    bind('last',refs('now')),bind('now',amounts(n=0)),
    Cond('sst_war_history = no sst_war_unknown = no','clear_variable = ssw_tracking '+' '.join(resetbucket(k) for k in ('now','last','live')))]))
emit('events/sst_war_book.txt','namespace = sstew\n'+ledger)
L('edict_sst_war_report','智能托管 · 战争经济','Stellar Steward · War economy')
L('edict_sst_war_report_desc','根据净产、库存、损失与船坞，判断下一轮补舰和战时建设方向。','Inspect stocks, replacement costs, shipyards and wartime priorities.')
L('sst_war_tip','查看物资和船坞预算。免费，一天后到期。','Free report. Expires after one day.')
emit('common/edicts/sst_war.txt','''sst_war_report = {
    length = 1
    icon = "GFX_edict_type_policy"
    resources = { category = edicts }
    potential = { is_ai = no }
    effect = { custom_tooltip = sst_war_tip hidden_effect = { country_event = { id = sstew.301 } } }
    ai_weight = { weight = 0 }
}''')
warback=nav(301,'战争经济 · 补舰与托管','War economy')
stores=nav(302,'库存与月缺口','Stock and monthly gaps')
dock=nav(303,'船坞与巨构 · 产能核算','Shipyard capacity')
modes=nav(304,'选择损失情景与联动','Loss assumptions and controls')
mega=nav(305,'巨型船坞 · 投资推演','Mega Shipyard investment')
priority=nav(306,'目前该让星球补什么？','Colony priorities')
def readprice(p,src):
    return block([mathv('war'+k,v) for k,v in p.items()]+[mathv('origin',src)])
def inc(k,v):return 'change_variable = { which = sst_'+k+' value = '+str(v)+' }'
def sub(k,v):return 'subtract_variable = { which = sst_'+k+' value = '+str(v)+' }'
def floor(k):return 'floor_variable = sst_'+k
def ceil(k):return 'ceiling_variable = sst_'+k
def calc_price():
    return [readprice(amounts(n=0),0),
        Cond('sst_war_preset = yes',readprice(refs('force'),'ssw_source'),
           Cond('sst_war_history = yes',readprice(refs('live'),5),
            Cond('sst_war_unknown = no',Cond(bio_ok,readprice(mauler,6),Cond(metal_ok,readprice(basic,7)))))),
        Cond('sst_war_unknown = yes',mathv('warx','ssw_live_x'))]
resources_zh=['合金','食物','能量币','矿物','消费品','稀有水晶','易爆微粒','异星天然气','活体金属','泽洛','暗物质','贸易']
resources_en=['Alloys','Food','Energy','Minerals','Goods','Crystals','Motes','Gas','Living metal','Zro','Dark matter','Trade']
tracked=['alloys','food','energy','minerals','consumer_goods','rare_crystals','volatile_motes','exotic_gases','sr_living_metal','sr_zro','sr_dark_matter','trade']
assert set(tracked)==set(res+['trade'])
def solvency():
    calc=calc_price()+[mathv('safe',1200),mathv('bind',0)]
    for idx,r in enumerate(tracked,1):
        i=str(idx)
        bill='sst_war'+charge[r] if r in charge else 0
        # Resources settle monthly. Losses are paid at each future quarter end.
        calc.extend([mathv('stock'+i,'value:sst_stock_'+r),low('stock'+i),
                     mathv('net'+i,'value:sst_flow_'+r),
                     mathv('drain',bill,('-','value:sst_q_'+r)) if r in charge else mathv('drain','sst_net'+i,('*',-3)),
                     mathv('gap'+i,'sst_drain',('/',3)),low('gap'+i),
                     mathv('check400','sst_drain',('*',400))])
        # Cap horizon before dividing. Recheck settlement at both adjacent integer boundaries.
        body=[mathv('cycles','sst_stock'+i,('/','sst_drain')),floor('cycles'),
              mathv('used','sst_drain',('*','sst_cycles')),
              Cond(check('used','>','sst_stock'+i),block([sub('cycles',1),sub('used','sst_drain')])),
              mathv('remainder','sst_stock'+i,('-','sst_used')),
              Cond(check('remainder','>=','sst_drain'),block([inc('cycles',1),sub('remainder','sst_drain')])),
              mathv('period','sst_cycles',('*',3)),
              inc('remainder','sst_net'+i),Cond(check('remainder','>=',0),block([
                  inc('period',1),inc('remainder','sst_net'+i),Cond(check('remainder','>=',0),inc('period',1))])),
              Cond(check('period','<','sst_safe'),block([mathv('safe','sst_period'),mathv('bind',idx)]))]
        calc.append(Cond(check('drain','>',0)+' '+check('check400','>','sst_stock'+i),block(body)))
        calc+=[rd('stock'+i,1),rd('net'+i,2),rd('gap'+i,2)]
    return calc+[mathv('fail','sst_safe',('+',1))]
def capacity():
    base=[mathv(k,0) for k in ('local','mega','bonus','planned','wreck','nummega','yards','effective','short','extra','through','tier1','tier2','tier3','tierrestored')]
    station=['root = { '+inc('local','prev.value:sst_yards_here')+' }']
    station.append(Cond('has_starbase_building = capital_yards','root = { '+inc('local',2)+' }'))
    for obj in ('growth_chamber','ring_growth_chamber'):
        station.append(Cond('has_starbase_building = '+obj+' owner = { has_technology = tech_growth_chamber_2 }',
                            'root = { '+inc('local',2)+' }'))
    # Only apply each per-module bonus to the module granting it.
    station.append(Cond('has_starbase_building = irassian_naval_yards','root = { '+inc('local','prev.value:sst_yards_normal')+' }'))
    station.append(Cond('exists = planet planet = { exists = owner.overlord has_holding = { holding = holding_orbital_assembly_complex owner = owner.overlord } }',
                        'root = { '+inc('local','prev.value:sst_yards_ring')+' }'))
    base.append('every_owned_starbase = { '+block(station)+' }')
    stages=[]
    for t,slots,pct in [('1',5,33),('2',10,67),('3',20,100),('restored',20,100)]:
        stages.append(Cond('is_megastructure_type = mega_shipyard_'+t,
            'root = { '+block([inc('mega',slots),inc('bonus',pct),inc('nummega',1),inc('tier'+t,1)])+' }'))
    for t,k in [('0','planned'),('ruined','wreck')]:
        stages.append(Cond('is_megastructure_type = mega_shipyard_'+t,'root = { '+inc(k,1)+' }'))
    base.append('every_owned_megastructure = { '+block(stages)+' }')
    # Country aggregate already contains Mega Shipyard speed. Never add the structural attribution twice.
    base.extend([mathv('yards','sst_local',('+','sst_mega')),mathv('speed','modifier:starbase_shipyard_build_speed_mult'),
                 mathv('factor',1,('+','sst_speed')),low('factor'),
                 mathv('one',90,('*','sst_factor')),mathv('effective','sst_one',('*','sst_yards')),
                 mathv('short','sst_ward',('-','sst_effective')),low('short'),
                 Cond(check('one','>',0),block([mathv('extra','sst_short',('/','sst_one')),ceil('extra')]),mathv('extra',-1)),
                 mathv('speedpct','sst_speed',('*',100)),rd('speedpct',1),rd('short',1),rd('effective',1),
                 mathv('unit',60),Cond(bio_ok,mathv('unit',75)),
                 mathv('through','sst_one',('/','sst_unit')),floor('through'),
                 'multiply_variable = { which = sst_through value = sst_yards }'])
    return base
firstline='每季预算　£alloys£ [Root.sst_wara]　£food£ [Root.sst_warf]　£rare_crystals£ [Root.sst_warc]\\n'
firsten='Quarterly bill   £alloys£ [Root.sst_wara]   £food£ [Root.sst_warf]   £rare_crystals£ [Root.sst_warc]\\n'
footer='合金库存 [Root.sst_stock1]，月净产 [Root.sst_net1]，还差 [Root.sst_gap1]／月。\\n每季需 [Root.sst_ward] 船坞日，可用约 [Root.sst_effective]。\\n按月结算，每季末一次补舰。未计价战损 [Root.sst_warx] 艘，若非零则账单不全。'
footen='Alloys [Root.sst_stock1], net [Root.sst_net1], gap [Root.sst_gap1]/mo.\\nYard-days [Root.sst_ward] needed, ~[Root.sst_effective] available.\\nMonthly net, quarterly payment. Unpriced recent losses [Root.sst_warx].'
origins=[('未匹配船型，仅看日常收支','No baseline, operating balance only'),('每季一艘','One per quarter'),('每季两艘','Two per quarter'),('每季六艘','Six per quarter'),('每季一战，较高均损','One battle per quarter'),('按近期被毁船型估价','Recent hull losses, proxy prices'),('无战损样本，假设每季一艘颚蚁','Assume one mauler per quarter'),('无战损样本，假设每季一艘护卫','Assume one corvette per quarter'),('每季两颚蚁和一织蛛','Two maulers and one weaver per quarter')]
origins.append(('不新增战损，只看日常收支','Operating balance, no losses'))
# Two dynamic lines are selected independently by generating a single exclusive text per pair.
overview=[]
for src,(label,eng) in enumerate(origins):
    for j,(zh,en) in enumerate(zip(['']+resources_zh,['']+resources_en)):
        z='§G未来 1200 个月内未见缺口§!' if not j else '§Y能付 [Root.sst_safe] 个整月，第 [Root.sst_fail] 月先缺'+zh+'§!'
        e='Funded for 1,200 months or more' if not j else 'Funded [Root.sst_safe] full months. Short of '+en+' in month [Root.sst_fail].'
        overview.append((check('origin','=',src)+' '+check('bind','=',j),label+'\\n'+firstline+z+'\\n'+footer,eng+'\\n'+firsten+e+'\\n'+footen))
fleetpage(301,'战争经济 · 还能打多久？','War economy · Runway',overview,solvency()+capacity(),[stores,dock,priority,modes,duels,close])
def ledgerlines(lo,hi):
    return '\\n'.join('£'+tracked[i-1]+'£  [Root.sst_stock'+str(i)+']   /   [Root.sst_net'+str(i)+']   /   [Root.sst_gap'+str(i)+']' for i in range(lo,hi))
fleetpage(302,'物资 · 谁在拖累补舰？','Resource balance',(
    '库存　／　月净产　／　要长期补齐的月缺口\\n'+ledgerlines(1,7)+'\\n包含目前维护费，未来贸易、战时增支和其他新订单另计。',
    'Stock   /   net per month   /   monthly gap\\n'+ledgerlines(1,7)+'\\nExisting upkeep included. Future changes and new orders excluded.'),solvency(),[nav(307,'战略资源和贸易','Strategic resources and trade'),priority,warback,close])
fleetpage(307,'战略资源与贸易','Strategic resources and trade',(
    '库存　／　月净产　／　月缺口\\n'+ledgerlines(7,13)+'\\n仅计当前流量。特殊舰和未识别配件可能另需资源。',
    'Stock   /   net per month   /   monthly gap\\n'+ledgerlines(7,13)+'\\nSpecial hulls and components may require more.'),solvency(),[stores,warback,close])
yardz='普通与星环 [Root.sst_local] 位，巨型 [Root.sst_mega] 位。\\n巨型船坞贡献 +[Root.sst_bonus]%，帝国合计 [Root.sst_speedpct]%，只用合计。\\n每季可用 [Root.sst_effective] 船坞日，需求 [Root.sst_ward]。\\n'
yarde='Base/ring slots [Root.sst_local], mega [Root.sst_mega].\\nMega +[Root.sst_bonus]%, country [Root.sst_speedpct]%. Total used once.\\n[Root.sst_effective] effective yard-days, [Root.sst_ward] needed.\\n'
caveat='\\n只看平均吞吐，未扣排队、修理、集结和地方修正。'
caveaten='\\nAverage capacity. No queues, repairs, travel or local modifiers.'
fleetpage(303,'补舰 · 造得完吗？','Shipyard throughput',match_group([
    (cond,yardz+zz+caveat,yarde+ee+caveaten) for cond,zz,ee in [
    (check('origin','=',0),'缺少可计价战损，不能判断。','No priced forecast.'),
    (check('origin','=',9),'当前假设没有新增战损。','No replacements assumed.'),
    (check('one','<=',0),'有效建造速度为零。','No effective build speed.'),
    (check('short','>',0),'§R每季积压约 [Root.sst_short] 船坞日，至少再加 [Root.sst_extra] 位。§!','Backlog +[Root.sst_short] yard-days. Add ≥[Root.sst_extra] slots.'),
    (check('warx','>',0),'有未计价战损，不能断言跟得上。','Unpriced hulls. Capacity uncertain.'),
    (check('warl','>',0),'平均工时够，长工期舰可能跨季。','Average OK. Long builds may cross quarters.'),
    ('always = yes','平均工时够。每位独立排产，仍可能跨季。','Average OK. Individual slots can still spill over.')]]),calc_price()+capacity(),[mega,modes,warback,close])
def mode_opts():
    opts=[]
    for num,tag in enumerate([1,2,6],1):
        for test,plan,z,e in [(bio_ok,mauler,'颚蚁','maulers'),(metal_ok,basic,'导弹护卫','corvettes')]:
            opts.append(B(301,L('sst_scenario_'+str(tag)+e,f'每季度损失 {tag} 艘'+z,f'{tag} '+e+' per quarter'),policy(multi(plan,tag),num),test))
    return opts+[B(301,L('sst_biowing','每季度两艘颚蚁＋一艘织蛛','Two maulers and a weaver'),policy({k:mauler[k]*2+weaver[k] for k in warfields},8),bio_ok),
       B(301,L('sst_noloss','仅按日常收支推演','No new losses'),policy(amounts(n=0),9)),
       B(301,L('sst_follow','恢复跟随近期战损','Follow recent losses'),resetbucket('force')+' clear_variable = ssw_source'),
       B(306,L('sst_standdown','暂停战时建设联动','Pause war priorities'),'set_variable = { which = ssw_paused value = 1 }','NOT = { is_variable_set = ssw_paused }'),
       B(306,L('sst_standup','恢复战时建设联动','Resume war priorities'),'clear_variable = ssw_paused','is_variable_set = ssw_paused'),warback,close]
fleetpage(304,'战争经济 · 选择假设','War economy · Scenario',(
    '默认使用启用模组后本月和前两个月的被毁军舰，按船型样本估价。未知船不猜价。没有记录时按每季一艘基础舰预警。\\n手选情景或交战推演会持续覆盖自动估算，直到恢复跟随。战时联动只改变已托管星球的建设优先级和已授权岗位。不会下单。',
    'By default, price military losses since activation in this month and the previous two. Unknown hulls are unpriced. No history uses a one-ship baseline if available.\\nManual or battle presets persist until reset. Priorities affect managed colonies in war. No orders.'),[],mode_opts())
def investment(bio):
    alloy=16500 if bio else 33000
    food=57750 if bio else 0
    return [mathv('pricea',alloy),mathv('pricef',food),mathv('hull',75 if bio else 60),
            mathv('peralloy',86 if bio else 110),mathv('perfood',250 if bio else 0)]
invest=calc_price()+capacity()+[Cond('country_uses_bio_ships = yes',block(investment(True)),block(investment(False))),
   mathv('missa','sst_pricea',('-','value:sst_stock_alloys')),low('missa'),ceil('missa'),
   mathv('missf','sst_pricef',('-','value:sst_stock_food')),low('missf'),ceil('missf'),
   mathv('power','value:sst_flow_energy',('-',40)),rd('power',2),
   mathv('canpay','value:sst_stock_alloys',('/','sst_peralloy')),floor('canpay'),low('canpay'),
   Cond(check('perfood','>',0),block([mathv('foodlimit','value:sst_stock_food',('/','sst_perfood')),floor('foodlimit'),low('foodlimit'),
       Cond(check('foodlimit','<','sst_canpay'),mathv('canpay','sst_foodlimit'))])),
   mathv('funded','sst_through'),Cond(check('canpay','<','sst_funded'),mathv('funded','sst_canpay'))]
for tier,n,add in [('a',5,.33),('b',10,.67),('c',20,1)]:
    invest+=[mathv('hypo'+tier,'sst_speed',('+',1+add),('*',90),('/','sst_hull')),low('hypo'+tier),floor('hypo'+tier),
             mathv('lanes','sst_yards',('+',n)),'multiply_variable = { which = sst_hypo'+tier+' value = sst_lanes }']
invest+=[mathv('fundmax','sst_hypoc'),Cond(check('canpay','<','sst_fundmax'),mathv('fundmax','sst_canpay'))]
nextyard=nav(308,'现有巨构 · 升级与修复','Upgrade or repair existing yards')
fleetpage(305,'巨型船坞 · 多建一座的收益','One more Mega Shipyard',(
    '已投产 [Root.sst_nummega] 座，基址 [Root.sst_planned]，可修复废墟 [Root.sst_wreck]。\\n现有船坞每季最多完工约 [Root.sst_through] 艘 [Root.sst_hull] 日样舰。\\n新增一座，分别算到各阶段（位数／帝国加速／全境整舰）\\nⅠ　5　＋33%　[Root.sst_hypoa]\\nⅡ　10　＋67%　[Root.sst_hypob]\\nⅢ 或修复　20　＋100%　[Root.sst_hypoc]\\n现货能买 [Root.sst_canpay] 艘，若已有新增满级船坞，最多补 [Root.sst_fundmax] 艘，未扣建造费。\\n从零建满约 20 年，另需 1 万凝聚力。对比现库存还差 [Root.sst_missa] 合金、[Root.sst_missf] 食物。建成后月能量约 [Root.sst_power]。未检查解锁、上限或开工条件。',
    'Online [Root.sst_nummega], sites [Root.sst_planned], ruins [Root.sst_wreck].\\nCurrent empty yards fit [Root.sst_through] sample [Root.sst_hull]-day hulls per quarter.\\nAdditional yard, slots / empire speed / whole hulls\\nI   5   +33%   [Root.sst_hypoa]\\nII  10  +67%   [Root.sst_hypob]\\nIII or restored  20  +100%  [Root.sst_hypoc]\\nCurrent stock buys [Root.sst_canpay]. With a new full yard, ≤[Root.sst_fundmax] funded before construction costs.\\nNew build ~20 years, 10k unity. Missing [Root.sst_missa] alloys and [Root.sst_missf] food. Energy net [Root.sst_power] after completion. Eligibility unchecked.'),invest,[nextyard,dock,stores,warback,close])
def upgrade_actions():
    # Simulate exactly one transition, never a cumulative sum of stages.
    rows=[]
    for key,slots,pct,upkeep,cn,en in [('wreck',20,100,40,'修复废墟','Repair'),('tier2',10,33,20,'Ⅱ 升 Ⅲ','II to III'),('tier1',5,34,10,'Ⅰ 升 Ⅱ','I to II'),('planned',5,33,10,'基址升 Ⅰ','Site to I')]:
        days=3600 if key=='wreck' else 1800
        unity=3200 if key=='wreck' else 2500
        steps=invest+[mathv('upgrade','sst_speed',('+',1+pct/100),('*',90),('/','sst_hull')),low('upgrade'),floor('upgrade'),
              mathv('lines','sst_yards',('+',slots)),'multiply_variable = { which = sst_upgrade value = sst_lines }',
              mathv('post','value:sst_flow_energy',('-',upkeep)),rd('post',2),
              Cond('country_uses_bio_ships = yes',block([mathv('pay',5000),mathv('ration',17500)]),block([mathv('pay',10000),mathv('ration',0)])),
              mathv('lefta','value:sst_stock_alloys',('-','sst_pay')),mathv('leftf','value:sst_stock_food',('-','sst_ration')),
              mathv('leftu','value:sst_stock_unity',('-',unity)),rd('lefta'),rd('leftf'),rd('leftu')]
        desc=(f'仅推进一座，新增 {slots} 位，全境速度再加 {pct} 个百分点。\\n每季 [Root.sst_hull] 日样舰理论上限从 [Root.sst_through] 到 [Root.sst_upgrade] 艘，建成后月能量 [Root.sst_post]。\\n基础工期 {days} 天，需 [Root.sst_pay] 合金、[Root.sst_ration] 食物、{unity} 凝聚力。\\n按现库存扣款后依次剩 [Root.sst_lefta]、[Root.sst_leftf]、[Root.sst_leftu]。负数是缺口。未核查开工条件。',
              f'One transition, +{slots} slots, +{pct} percentage points.\\n[Root.sst_hull]-day sample per quarter [Root.sst_through] to [Root.sst_upgrade]. Energy net [Root.sst_post].\\n{days} days, [Root.sst_pay] alloys, [Root.sst_ration] food and {unity} unity.\\nRemaining [Root.sst_lefta], [Root.sst_leftf], [Root.sst_leftu]. Negative means short. Eligibility unchecked.')
        pageid=309+len(rows)
        fleetpage(pageid,cn,en,desc,steps,[nextyard,mega,warback,close])
        rows.append(B(pageid,L('sst_upgrade_'+key,cn,en),when=check(key,'>',0)))
    return rows
fleetpage(308,'巨型船坞 · 现有资产','Existing Mega Shipyards',(
    '基址 [Root.sst_planned]　Ⅰ [Root.sst_tier1]　Ⅱ [Root.sst_tier2]　Ⅲ [Root.sst_tier3]\\n已修复 [Root.sst_tierrestored]　可修复废墟 [Root.sst_wreck]\\n永久废墟不计。选择现有阶段，单独推演下一步。\\n当前按空队列每季度能完工 [Root.sst_through] 艘样舰，现货可支付 [Root.sst_canpay] 艘，两项同时满足 [Root.sst_funded] 艘。未预留其他订单。',
    'Sites [Root.sst_planned]   I [Root.sst_tier1]   II [Root.sst_tier2]   III [Root.sst_tier3]\\nRestored [Root.sst_tierrestored]   Ruined [Root.sst_wreck]\\nPermanent ruins excluded. Choose a single transition.\\nEmpty yards fit [Root.sst_through] per quarter, stocks fund [Root.sst_canpay], combined [Root.sst_funded]. No other reservations.'),invest,upgrade_actions()+[mega,dock,warback,close])
status=[('is_variable_set = ssw_paused','已暂停联动。','Priorities paused.'),('is_at_war = no','当前和平，只做推演。','Peace. Forecast only.')]
for r,z,e in [('energy','能量币','energy'),('food','食物','food'),('minerals','矿物','minerals'),('consumer_goods','消费品','goods'),('alloys','合金','alloys')]:
    status.append(('sst_war_'+r+' = yes','§Y优先补'+z+'。§!','Prioritize '+e+'.'))
status.append(('always = yes','当前没有适用的建设切换。','No applicable priority change.'))
fleetpage(306,'战时托管 · 补哪条生产线？','War priorities',match_group([
    (test,z+'\\n只有开启星球自动化和规划建设的适配星球才会跟进。科研与凝聚力特化保持原方向。先保基础资源，再补战损。缺口消失或停战后恢复原逻辑。\\n星球不会建造船坞。未计价战损 [Root.sst_warx] 艘。战略资源缺口需单独处理。',
    e+'\\nRequires eligible colonies with designation construction enabled. Research and unity specializations are preserved. Reverts on recovery or peace.\\nNo shipyard orders. Unpriced losses [Root.sst_warx]. Check strategic resources manually.') for test,z,e in status]),calc_price(),[modes,stores,dock,warback,close])
