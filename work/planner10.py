"""Country-scope planner. Evaluated only on opening a report."""
L('sst_plan_home','理论产能与其他参谋','Potential capacity and other reports')
L('edict_sst_plan','智能托管 · 下一步做什么？','Stellar Steward · Next move')
L('edict_sst_plan_desc','先保供应，再比较军备、科研、法令和巨构。按当前局势重算。','Check supplies, then compare military, research, policies and investments.')
L('sst_plan_tip','免费推演。玩家选择方向，托管按授权执行。交易由你确认。','Free projection. You set goals and permissions. Confirm trades yourself.')
emit('common/edicts/sst_plan.txt','''sst_plan = {
    length = 1
    icon = "GFX_edict_type_policy"
    resources = { category = edicts }
    potential = { is_ai = no }
    effect = { custom_tooltip = sst_plan_tip hidden_effect = { country_event = { id = sstew.701 } } }
    ai_weight = { weight = 0 }
}''')
def plan_prefs():
    steps=[]
    for name,legal in [('plan_mode',[0,1,2,3]),('plan_months',[60,120,240])]:
        steps.extend([mathv(name,legal[0]),Cond('is_variable_set = ssw_'+name,mathv(name,'ssw_'+name)),
                      Cond('NOR = { '+' '.join(check(name,'=',n) for n in legal)+' }',mathv(name,legal[0]))])
    return steps

def plan10_inputs():
    steps=plan_prefs()+calc_price()+[Cond('is_at_war = no sst_war_preset = no sst_war_history = no sst_war_unknown = no',readprice(amounts(n=0),9))]
    steps+=capacity()+staffing()+scientific+[mathv('plan_slow','sst_slow'),mathv('plan_gap','sst_wara',('/' ,3),('-','value:sst_flow_alloys')),low('plan_gap'),mathv('plan_fallback',0)]
    for r,p in zip(res,[1,1,1,2,4,10,10,10,20,20,20]):
        steps.extend([mathv('px_'+r,0),Cond('can_buy_on_market = '+r,mathv('px_'+r,'value:sst_quote_'+r)),
            mathv('plan_price_'+r,'sst_px_'+r),Cond(check('px_'+r,'<=',0),block([mathv('plan_price_'+r,p),inc('plan_fallback',1)]))])
    return steps
for _file10 in ['tech10.py','relations10.py','mega10.py']:
    exec(compile((home/_file10).read_text(encoding='utf8'),_file10,'exec'))
mega10_pages()

def plan_cash():
    w=plan10_inputs()+solvency()[len(calc_price()):]
    w+=[mathv('quarters','sst_plan_months',('/',3)),mathv('pspending',0),mathv('pissues',0),
        mathv('pfloat','value:sst_stock_trade'),mathv('pcash','sst_pfloat',('/','sst_plan_months'),('+','value:sst_flow_trade')),
        Cond(check('pcash','>','sst_pfloat'),mathv('pcash','sst_pfloat')),low('pcash'),mathv('pstart','sst_pcash')]
    # Horizons end on a quarterly payment. Under constant flows, minimum balance
    # occurs at the start or the last payment. Never assume future sales.
    for r in tracked+['unity']:
        w+=[mathv('end_'+r,'value:sst_flow_'+r,('*','sst_plan_months'),('+','value:sst_stock_'+r))]
        if r in charge:w.extend([mathv('due','sst_war'+charge[r],('*','sst_quarters')),sub('end_'+r,'sst_due')])
        w.append(mathv('order_'+r,0))
    # First binding non-alloy shortage has priority over the rest.
    for first in [True,False]:
        for r in tracked[1:-1]:
            k='order_'+r
            request=[mathv(k,'sst_end_'+r,('*',-1),('/','sst_plan_months')),ceil(k),
                  Cond(check(k,'>',buy[res.index(r)]),mathv(k,buy[res.index(r)])),
                  mathv('aff','sst_pcash',('/','sst_px_'+r)),floor('aff'),
                  Cond(check(k,'>','sst_aff'),mathv(k,'sst_aff')),
                  mathv('pcost','sst_'+k,('*','sst_px_'+r)),sub('pcash','sst_pcost'),
                  mathv('filled','sst_'+k,('*','sst_plan_months')),inc('end_'+r,'sst_filled')]
            idx=check('bind','=',tracked.index(r)+1)
            gate=(idx if first else 'NOT = { '+idx+' }')+' '+check('end_'+r,'<',0)+' '+check('px_'+r,'>',0)
            w.append(Cond(gate,block(request)))
    w.extend([mathv('py',3),mathv('pb',6),mathv('pfeed','sst_end_minerals'),mathv('pfeedpx','sst_plan_price_minerals'),
            Cond('is_robot_empire = yes',block([mathv('py',4),mathv('pb',8)])),
            Cond('is_catalytic_empire = yes',block([mathv('py',3.75),mathv('pb',9),mathv('pfeed','sst_end_food'),mathv('pfeedpx','sst_plan_price_food'),
                   Cond('is_robot_empire = yes',block([mathv('py',5),mathv('pb',12)]))])),
            mathv('pcap','sst_pfeed',('/','sst_pb'),('/','sst_plan_months')),floor('pcap'),low('pcap'),
            mathv('psustain','sst_wara',('-','value:sst_q_alloys'),('/','sst_py'),('/',3)),ceil('psustain'),low('psustain'),
            mathv('pleft',-1),mathv('pgroups',0),mathv('pvalue',0),mathv('ptrials',0)])
    # Price of the smallest integer order displacing exactly the first
    # otherwise necessary forge group. Units quoted in trade per alloy.
    w.extend([mathv('pfull','sst_end_alloys',('*',-1),('/','sst_plan_months'),('/','sst_py')),ceil('pfull'),low('pfull'),
      mathv('pswitch',0),mathv('pceiling',0),mathv('pswitchcost',0),mathv('pfree','sst_pcash'),
      Cond(check('pfull','>',0)+' '+check('pfull','<=','sst_pcap'),block([
        mathv('pother','sst_pfull',('-',1),('*','sst_py')),
        mathv('pswitch','sst_end_alloys',('*',-1),('/','sst_plan_months'),('-','sst_pother')),ceil('pswitch'),
        low('pswitch',1),mathv('pceiling','sst_pb',('*','sst_pfeedpx'),('/','sst_pswitch')),
        mathv('pswitchcost','sst_pswitch',('*','sst_px_alloys'))]))])
    for q in range(11):
        body=[inc('ptrials',1),mathv('need','sst_end_alloys',('*',-1)),mathv('units','sst_plan_months',('*',q)),sub('need','sst_units'),low('need'),
            mathv('groups','sst_need',('/','sst_py'),('/','sst_plan_months')),ceil('groups'),
            Cond(check('groups','>','sst_pcap'),mathv('groups','sst_pcap')),
            mathv('made','sst_groups',('*','sst_py'),('*','sst_plan_months')),sub('need','sst_made'),low('need'),
            mathv('opcost','sst_groups',('*','sst_pb'),('*','sst_pfeedpx'),('+','sst_qcash'))]
        win='OR = { '+check('pleft','<',0)+' '+check('need','<','sst_pleft')+' AND = { '+check('need','=','sst_pleft')+' '+check('opcost','<','sst_pvalue')+' } }'
        body+=[Cond(win,block([mathv('pleft','sst_need'),mathv('order_alloys',q),mathv('pgroups','sst_groups'),mathv('pvalue','sst_opcost')]))]
        w+=[mathv('qcash','sst_px_alloys',('*',q)),Cond(check('qcash','<=','sst_pcash')+(' '+check('px_alloys','>',0) if q else ''),block(body))]
    w.extend([mathv('qcash','sst_px_alloys',('*','sst_order_alloys')),sub('pcash','sst_qcash'),mathv('pspending','sst_pstart',('-','sst_pcash')),
        mathv('pdraw','sst_pgroups',('*','sst_pb')),mathv('ptotal','sst_pdraw',('*','sst_plan_months')),
        Cond('is_catalytic_empire = yes',sub('end_food','sst_ptotal'),sub('end_minerals','sst_ptotal')),
        mathv('pnew','sst_pgroups',('*','sst_py'),('+','sst_order_alloys'),('*','sst_plan_months')),inc('end_alloys','sst_pnew'),
        mathv('ptotal','sst_pspending',('*','sst_plan_months')),sub('end_trade','sst_ptotal')])
    for r in tracked+['unity']:w.append(Cond(check('end_'+r,'<',0),inc('pissues',1)))
    # Delay by d complete months forfeits d*new monthly output. The old
    # first shortage is an additional conservative bound before startup.
    w.extend([mathv('pdelay',0),mathv('padded','sst_pgroups',('*','sst_py')),
        Cond(check('padded','>',0)+' '+check('pleft','=',0),block([
            mathv('pdelay','sst_end_alloys',('/','sst_padded')),floor('pdelay'),low('pdelay'),
            Cond(check('pdelay','>','sst_safe'),mathv('pdelay','sst_safe'))])),
        mathv('pstartby','sst_pdelay',('+',1))])
    return w

def plan_staff():
    steps=leaders()+[mathv(k,0) for k in ['pslots','predeploy','popen','pready','pchief','pbuild','padmin','pbusy']]
    # Prioritize existing forge vacancies with unemployed workers. Limit to
    # relevant jobs and local slack, without asserting actual pop assignment.
    review=[mathv('pslots','prev.value:sst_open_forge'),mathv('pslack','prev.trigger:num_unemployed'),low('pslack'),
            inc('popen','sst_pslots'),Cond(check('pslack','<','sst_pslots'),mathv('pslots','sst_pslack')),
            inc('pready','sst_pslots'),Cond(check('pslots','>','sst_predeploy'),block([mathv('predeploy','sst_pslots'),'prev = { save_event_target_as = sst_focus }']))]
    valid='OR = { '+' '.join('AND = { has_available_jobs = '+j+' any_owned_pop_group = { can_work_specific_job = '+j+' } }' for j in jobgroups[3])+' }'
    take=[Cond(valid,'root = { '+block(review)+' }'),
          Cond('exists = leader leader = { has_trait = leader_trait_architectural_interest }','root = { '+inc('pchief',1)+' }'),
          Cond('NOT = { exists = leader }','root = { '+inc('padmin',1)+' }'),
          Cond('has_building_construction = yes','root = { '+inc('pbusy',1)+' }')]
    # Existing shipyard bonuses are already in the aggregate. Show only
    # marginal breakpoints. Never assume an agenda is currently inactive.
    steps+=['every_owned_planet = { '+block(take)+' }',mathv('pwork','sst_pgroups',('*',100)),
            mathv('pneed','sst_pwork',('-','sst_pready')),low('pneed'),
            mathv('pincrease','sst_yards',('*',9)),mathv('pstage','sst_short',('-','sst_pincrease')),low('pstage'),
            mathv('pfinish','sst_pstage',('-','sst_pincrease')),low('pfinish'),
            Cond('has_paragon_dlc = yes has_tradition = tr_supremacy_adopt is_nomadic = no',mathv('pbuild',1)),
            mathv('pbasecost','sst_extra',('*',50)),low('pbasecost'),
            mathv('pslotsok','sst_end_alloys',('-','sst_pbasecost')),
            mathv('penergy','sst_plan_months',('-',6),('*','sst_extra')),mathv('pmaint','sst_end_energy',('-','sst_penergy'))]
    return steps

emit('common/script_values/sst_open_forge.txt','sst_open_forge = { base = 0 '+' '.join('complex_trigger_modifier = { trigger = free_jobs_of_type parameters = { job = '+j+' } mode = add }' for j in jobgroups[3])+' }')

def plan_portfolio():
    w=plan_cash()+plan_staff()
    # Share the cash limit between subsidies and the proposed purchases.
    # No use of peacetime training losses from the standalone war report.
    for step in edsteps[len(calc_price()+capacity()+staffing()):]:
        if step==mathv('trade','value:sst_flow_trade'):step+='\n'+sub('trade','sst_pspending')
        step=step.replace('sst_need_alloys = yes',check('plan_gap','>',0)).replace('sst_need_food = yes',check('gap2','>',0))
        w.append(step)
    # labsteps split between supply and the 10 candidate allocations
    for step in labsteps[len(scientific):]:
        if 'which = sst_supply value = value:sst_flow_minerals' in step:
            step+='\n'+Cond('is_hive_empire = yes is_catalytic_empire = no',sub('supply','sst_pdraw'))
        w.append(step)
    w+=plan_size_steps+relations10_calc()+tech10_calc(with_staff=True)+mega10_calc()
    w+=[mathv('pmega',0),mathv('plab',0),mathv('pdelta','sst_bestmin',('-','sst_lowest')),low('pdelta'),rd('pdelta',2),
        Cond(check('bestcase','>',0)+' '+check('pdelta','>',0)+' '+check('pissues','=',0),mathv('plab',1)),
        Cond(check('mgvalue','>',0)+' '+check('pissues','=',0)+' '+' '.join(check('end_'+k,'>=','sst_mg'+k) for k in _mgres),mathv('pmega',1))]
    return w

def p10gate(*tests):return ' '.join(tests)
def p10or(*tests):return 'OR = { '+' '.join('AND = { '+t+' }' for t in tests)+' }'
def p10mode(n):return check('plan_mode','=',n)
def p10gt(k):return check(k,'>',0)
def p10eq(k,n):return check(k,'=',n)

# A higher-priority class always wins. Never convert influence, research or
# disloyalty into a made-up trade price. Compare actual alternatives within class.
def choose_plan():
    w=plan_portfolio()+[mathv('plan_first',0),mathv('plan_next',0),mathv('plan_count',0)]
    urgent=p10gt('dpurgent')
    danger=check('safe','<','sst_plan_months')
    fleet=p10gt('short')
    gap=check('plan_gap','>',0)
    costs=p10gt('pickset')
    technology=p10gt('ttbest')+' '+p10gt('ttpickcount')+' '+check('ttmonths','<=','sst_plan_months')
    scale=p10gt('record')+' '+p10or(p10gt('gain'),p10gt('save'))
    manage=p10gt('padmin')+' '+p10or(p10gt('off'),p10gt('sci'))
    links=p10gt('dpbest')
    risk=[(1,p10or(p10gt('warx'),p10eq('origin',0))),
          (2,urgent),(3,check('end_unity','<',0)+' '+check('safe','>=','sst_plan_months')),
          (4,danger+' '+p10eq('bind',1)+' '+p10gt('pleft')),
          (5,danger+' '+p10eq('bind',1)+' '+p10gt('pgroups')),
          (6,danger+' '+p10eq('bind',1)),(7,danger),(3,check('end_unity','<',0)),
          (8,fleet),(9,p10eq('dpbest',2))]
    future=[(10,technology),(11,p10gt('plab')),(12,scale),(13,costs),(14,p10gt('pmega')),
            (15,manage),(16,links),(17,gap),(18,'has_tradition = tr_virtuality_adopt'),(19,'always = yes')]
    # Reorder all viable alternatives using the selected strategy.
    orders=[[14,10,13,11,12,15,16,17,18,19],[10,11,12,13,18,14,15,16,17,19],
            [17,13,10,14,16,15,12,11,18,19],[12,18,15,10,13,11,14,16,17,19]]
    for idx,gate in risk+[(key,p10mode(mode)+' '+dict(future)[key]) for mode,order in enumerate(orders) for key in order]:
        if idx==16:gate+=' NOT = { '+p10eq('dpbest',2)+' } '+p10eq('dpurgent',0)
        if idx==17:gate+=' NOR = { AND = { '+danger+' '+p10eq('bind',1)+' } }'
        if idx in (6,7):gate+=' '+(p10eq('pgroups',0)+' '+p10eq('pleft',0) if idx==6 else 'NOT = { '+p10eq('bind',1)+' }')
        if idx==5:gate+=' '+p10eq('pleft',0)
        if idx==3 and gate==check('end_unity','<',0):gate+=' '+danger
        if idx==19:gate+=' '+p10eq('plan_first',0)
        w.append(Cond(gate,block([inc('plan_count',1),Cond(p10eq('plan_first',0),mathv('plan_first',idx),Cond(p10eq('plan_next',0),mathv('plan_next',idx)))])))
    w.extend(rd(k,2) for k in ['pspending','pcash','pleft','plan_gap','pdraw','pvalue','mgvalue','pstart','pmaint','pslotsok','ttgain','supply'])
    return w

p10home=B(601,'sst_plan_home')
p10set=nav(602,'换目标或推演期限','Goal and horizon')
p10buy=nav(603,'补缺月单 · 仅供确认','Review monthly orders')
p10mix=nav(604,'合金 · 买入还是增产？','Buy or produce alloys')
p10yard=nav(605,'船坞、议程和岗位','Yards, agendas and jobs')
p10compare=nav(606,'其他投入和预算冲突','Compare alternatives')
p10links=nav(607,'所有参谋与假设','All reports and assumptions')
p10jobs=nav(608,'哪些星球适合先动？','Available staff and governors')
p10moves=[
 ('维持现状','Hold',607,'',''),
 ('先补齐战损样本','Check missing losses',304,'有损失未能计价。先在战争经济选一个贴近本局的损失情景，再核对现金流。','Unpriced losses. Pick a representative scenario before relying on the budget.'),
 ('复核付费协议','Review paid pacts',622,'按月净额，影响力将在一个月内见底。核对维持费和联盟价值，再决定是否撤销。','Influence runs out within a month. Verify fees and strategic value.'),
 ('先止住凝聚力赤字','Stop unity losses',510,'凝聚力期末约 [Root.sst_end_unity]。缓开新法令，优先检查已启用项目和维护。','Projected unity [Root.sst_end_unity]. Review active edicts before adding more.'),
 ('先补冶金原料或削减补舰','Secure forge inputs',604,'用足方案后仍差 [Root.sst_pleft] 合金。不要先扩船坞，核对原料和贸易上限。','Still short [Root.sst_pleft] alloys. Check inputs and trade before expanding shipyards.'),
 ('先增产合金','Add forge capacity',604,'每月加购 [Root.sst_order_alloys] 合金，增配 [Root.sst_pwork] 冶金劳动力。每月多耗 [Root.sst_pdraw] 原料。保守起见，第 [Root.sst_pstartby] 月就要有新增产出。','Buy [Root.sst_order_alloys] alloys/mo and add [Root.sst_pwork] forge workforce using [Root.sst_pdraw] inputs/mo. Target first output by month [Root.sst_pstartby].'),
 ('优先核对合金买单','Check alloy orders',603,'建议每月增购 [Root.sst_order_alloys] 合金。先核对已有月单和成交价。','Consider buying [Root.sst_order_alloys] extra alloys per month. Verify orders and price.'),
 ('先解决首个缺口','Secure basic supplies',603,'见月单与物资表。无报价或贸易额不足时，优先转岗、增产或削减支出。','See orders. If trade or quotes are missing, reassign staff or cut spending.'),
 ('补舰先看船坞','Fix yard throughput',605,'每季欠 [Root.sst_short] 船坞日。现有 [Root.sst_yards] 个槽，先查队列、军事议程和增建成本。','Short [Root.sst_short] yard-days each quarter with [Root.sst_yards] slots. Check queues and agenda.'),
 ('稳定附庸忠诚','Check subject loyalty',623,'有 [Root.sst_dpdisloyal] 个负忠诚附庸。先核对资源条款和忠诚趋势，未预支条约收入。','[Root.sst_dpdisloyal] disloyal subjects. Check terms. No extra income assumed.'),
 ('核对首选科技','Check the next technology',631,'若抽到首选科技，按当前科研约需 [Root.sst_ttmonths] 个月。比较备选再换题。','If offered, the best eligible target takes about [Root.sst_ttmonths] months. Check alternatives.'),
 ('补最慢的科研方向','Lift the weakest field',606,'若能新增 300 研究劳动力，等成本最慢一系预计每月提升 [Root.sst_pdelta] 等效科研点。','With 300 more research workforce the weakest field gains [Root.sst_pdelta] adjusted points/mo.'),
 ('先核实降规模路径','Review size reduction',112,'单项上限约省 [Root.sst_record] 规模，等效科研 +[Root.sst_gain]%，传统费用 −[Root.sst_save]%。核实取得条件。','One option saves ~[Root.sst_record] size. Science +[Root.sst_gain]%, traditions −[Root.sst_save]%. Verify eligibility.'),
 ('核对可负担法令','Review affordable edicts',606,'计入买单后，法令组合另需 [Root.sst_paid] 凝聚力，月耗 [Root.sst_bill] 凝聚力和 [Root.sst_overhead] 贸易额。','After orders, the subset costs [Root.sst_paid] unity plus [Root.sst_bill] unity and [Root.sst_overhead] trade/mo.'),
 ('优先复核巨构投资','Consider a megaproject',641,'含工期约 [Root.sst_mgpayback] 月回本，期内预计净增 [Root.sst_mgvalue] 贸易等值。核对施工队列。','Payback in [Root.sst_mgpayback] months including build. Net [Root.sst_mgvalue] trade equivalent. Check queues.'),
 ('先看空缺总督','Fill governor vacancies',608,'有 [Root.sst_padmin] 处未检出直属总督。空闲官员最高 [Root.sst_off] 级，科学家 [Root.sst_sci] 级。','[Root.sst_padmin] local vacancies. Best idle official [Root.sst_off], scientist [Root.sst_sci].'),
 ('复核外交成本','Review diplomatic costs',621,'有 [Root.sst_dpcount] 类协议或联邦事项可复核。影响力净额 [Root.sst_dpnet]。','[Root.sst_dpcount] diplomatic checks. Net influence [Root.sst_dpnet].'),
 ('建立持续补舰产能','Sustain replacement',604,'短期有库存可用。若长期维持损失且不买入，需增配约 [Root.sst_psustain] 组冶金。','Stocks last this horizon. Sustaining losses without orders takes [Root.sst_psustain] extra forge groups.'),
 ('复核虚拟殖民地边际收益','Check virtual colonies',505,'先比较增开殖民地的产出折损和岗位收益，再决定是否扩张。','Check the marginal change across virtual colonies before expanding.'),
 ('维持现状，核对扩张门槛','Hold and review expansion',516,'已评估方案中没有充分依据要求立即改动。先看新殖民地需要多大增量才能抵销规模。','No immediate change justified. Check the output a new colony needs to offset size.')]
p10desc=[]
p10opt=[]
for j,(z,e,d,zc,ec) in enumerate(p10moves[1:],1):
    for top,xx,yy in (('plan_first','首选　','First · '),('plan_next','备选　','Next · ')):
        p10opt.append(B(d,L('sst_'+top+'_'+str(j),xx+z,yy+e),when=p10eq(top,j)))
    for k in (range(2,13) if j==7 else [1 if j in [4,5,6] else 0]):
        zh='§Y'+z+'§!\\n'+zc
        en='§Y'+e+'§!\\n'+ec
        if k:
            zh+='\\n\\n不调整时，第 [Root.sst_fail] 个月先缺'+resources_zh[k-1]+'。'
            en+='\\n\\nUnchanged, '+resources_en[k-1]+' runs short in month [Root.sst_fail].'
        gate=p10eq('plan_first',j)+(' '+p10eq('bind',k) if j==7 else '')
        p10desc.append((gate,zh+'\\n\\n推演 [Root.sst_plan_months] 月　月单约 [Root.sst_pspending] 贸易额\\n先保供，再按目标比较。备选单独核算，执行后重算。',
                        en+'\\n\\n[Root.sst_plan_months] months   Orders ~[Root.sst_pspending] trade/mo\\nSupply first. Choose one option, then refresh.'))
cpage(601,'理论产能 · 假定岗位全部到位','Potential at full staffing',p10desc,choose_plan(),[B(701,'sst_joint_home')]+p10opt+[nav(611,'前期连败，撑得住吗？','Early loss stress test'),p10mix,p10compare,p10links,p10set,close])
opt602=[B(1501,'sst_nav_1501'),B(1401,'sst_nav_1401'),B(1601,'sst_nav_1601')]
for a,(zh,en) in enumerate([('均衡','Balanced'),('科研','Research'),('战备','Military'),('传统和飞升','Traditions and ascension')]):
    opt602.append(B(701,L('sst_goal_'+str(a),zh,en),'set_variable = { which = ssw_plan_mode value = '+str(a)+' }'))
for months in [60,120,240]:
    opt602.append(B(701,L('sst_period_'+str(months),str(months)+' 个月',str(months)+' months'),'set_variable = { which = ssw_plan_months value = '+str(months)+' }'))
cpage(602,'设定目标和期限','Planning preferences',[(p10mode(i),'当前为'+z+'，推演 [Root.sst_plan_months] 月。\\n\\n各目标都先处理已知断供和船坞瓶颈。均衡先看能回本的巨构，科研先看科技与最弱学科，战备先看持续补舰，传统先比较降规模。\\n每次修改一项并重算。','Current goal '+e+', [Root.sst_plan_months] months.\\nSupply and yard shortages take precedence. Then prefer investment, science, replacement or size relief respectively. Each change refreshes the plan.') for i,(z,e) in enumerate([('均衡','balanced'),('科研','research'),('战备','military'),('传统和飞升','traditions')])],plan_prefs(),opt602+[B(701,'sst_joint_home'),close])
cash10=plan_cash()+[rd('end_'+r,1) for r in tracked+['unity']]+[rd(k,2) for k in ['pspending','pcash','pstart','pvalue','pleft','pdraw','plan_gap']]
def ledger10(lang):
    names=(resources_zh+['凝聚力'],resources_en+['Unity'])[lang]
    rows=[name+'　[Root.sst_order_'+r+'] / [Root.sst_end_'+r+']' for name,r in zip(names,tracked+['unity'])]
    return '\\n'.join('      '.join(rows[i:i+2]) for i in range(0,len(rows),2))
cpage(603,'补缺方案 · 手动确认','Review orders',(
    '每月增购 / 期末结余（含增产）\\n'+ledger10(0)+'\\n月预算 [Root.sst_pstart]，拟用 [Root.sst_pspending]。\\n按现价，未计涨价与卖单。请核对现有订单，负数需另补。','Buy/mo and closing stocks including production\\n'+ledger10(1)+'\\nBudget [Root.sst_pstart], proposed [Root.sst_pspending]. No sales or price drift. Check orders. Negative balances need further action.'),cash10,[p10mix,p10yard,p10home,close])
def mix10(food,quote):
    return ('每月合金净缺 [Root.sst_plan_gap]。不动库存、不买入需增配 [Root.sst_psustain] 组。\\n\\n用库存撑 [Root.sst_plan_months] 月，建议每月买 [Root.sst_order_alloys]，另加 [Root.sst_pgroups] 组。每组 100 劳动力。月耗'+('食物' if food else '矿物')+' [Root.sst_pdraw]。期末仍缺 [Root.sst_pleft]。\\n\\n比较了 [Root.sst_ptrials] 种月单。按投入折价约 [Root.sst_pvalue] 贸易额/月。'+('' if quote else '无合金报价，只算增产。')+'未计转岗损失、建设时间和岗位修正。',
            'Alloy deficit [Root.sst_plan_gap]/mo. Without orders or reserves add [Root.sst_psustain] groups.\\n\\nOver [Root.sst_plan_months] months buy [Root.sst_order_alloys]/mo and add [Root.sst_pgroups] groups of 100 workforce, using [Root.sst_pdraw] '+('food' if food else 'minerals')+'/mo. Still short [Root.sst_pleft].\\n[Root.sst_ptrials] trials. Inputs worth [Root.sst_pvalue] trade/mo. '+('' if quote else 'No alloy quote. ')+'No job bonuses, delays or displaced output.')
cpage(604,'合金 · 买入还是增产？','Alloy supply',[('is_catalytic_empire = '+('yes' if f else 'no')+' '+check('px_alloys','>' if q else '<=',0),*mix10(f,q)) for f in [False,True] for q in [False,True]],cash10,[nav(610,'合金跌到多少值得买？','Alloy break-even'),B(611,'sst_nav_611'),p10buy,p10jobs,p10yard,modes,p10home,close])
price10=[(p10eq('pfull',0),'库存与净产已能维持这个期限。单为保供，无需增购合金。','Stocks and production already cover this horizon. No alloy order needed.'),
 (check('pfull','>','sst_pcap'),'不买合金需新增 [Root.sst_pfull] 组，但原料只够 [Root.sst_pcap] 组。先补原料或核算缺口，再比较价格。','Without buying, [Root.sst_pfull] groups needed, inputs cover [Root.sst_pcap]. Address shortages first.')]
for q in (0,1):
    price10.append((p10gt('pswitch')+' '+check('px_alloys','>' if q else '<=',0),
     '若只靠增产，需要 [Root.sst_pfull] 组。每月买 [Root.sst_pswitch] 合金可少开一组。单价低于约 [Root.sst_pceiling] 贸易额才比这组原料便宜。\\n\\n'+('当前报价 [Root.sst_px_alloys]，对应月支出 [Root.sst_pswitchcost]，可用 [Root.sst_pfree]。' if q else '无合金报价，仅展示临界值，不建议挂单。')+'\\n只比较省下第一组。价格更低时可能值得多买，最终数量看合金页。原料无报价按 1 估值。',
     'Production alone requires [Root.sst_pfull] groups. Buying [Root.sst_pswitch]/mo replaces the first one. Below ~[Root.sst_pceiling] trade each, this costs less than its inputs.\\n\\n'+('Quote [Root.sst_px_alloys], monthly cost [Root.sst_pswitchcost], available [Root.sst_pfree].' if q else 'No quote. Threshold only.')+'\\nLower prices may justify larger orders. See the alloy page. Missing input prices valued at 1.'))
cpage(610,'合金 · 少开一组的临界价','Replacing the first forge group',price10,cash10+[rd(k,2) for k in ['pceiling','pswitchcost','pfree','px_alloys']],[p10mix,p10home,close])

p10work=plan_cash()+plan_staff()+[rd(k,1) for k in ('pmaint','pslotsok','pstage','pfinish','pneed')]
cpage(605,'补舰 · 先扩建还是先调度？','Yard bottlenecks',[(p10eq('pbuild',i),
    '每季需求 [Root.sst_ward] 船坞日，现有 [Root.sst_effective]。含巨型船坞 [Root.sst_mega] 槽。缺 [Root.sst_short] 船坞日。\\n\\n普通船坞方案估增 [Root.sst_extra] 槽，基价 [Root.sst_pbasecost] 合金。按 180 天并行完工，期末合金 [Root.sst_pslotsok]，能量 [Root.sst_pmaint]。未计升级和排队，负数须先补，−1 槽代表无有效建速。\\n\\n'+('若尚未加成，军事建设议程在途 +10 点后缺 [Root.sst_pstage] 日，完成 +20 点后缺 [Root.sst_pfinish] 日。两者不叠加。' if i else '未检出普通军事建设议程的前置条件。'),
    'Yard-days per quarter [Root.sst_ward] required, [Root.sst_effective] available, [Root.sst_short] short. Mega slots [Root.sst_mega].\\n\\n[Root.sst_extra] regular slots, base price [Root.sst_pbasecost] alloys. If built in parallel in 180 days, ending alloys [Root.sst_pslotsok], energy [Root.sst_pmaint]. Check upgrades and queues. −1 means zero speed.\\n'+('If no current bonus, buildup agenda +10 or +20 points leaves [Root.sst_pstage] or [Root.sst_pfinish] days short. No stacking.' if i else 'Regular buildup prerequisites missing.')) for i in (0,1)],p10work,[dock,mega,p10jobs,p10home,close])
# Explicitly label what consumes the shared resource. No double-booked policy.
def compare10():
    w=plan_portfolio()
    w+=[mathv('punit','sst_end_unity',('-','sst_paid'),('-','sst_mgunity')),mathv('pbill','sst_bill',('*','sst_plan_months')),sub('punit','sst_pbill'),
        mathv('psigned','sst_reserve',('-','sst_paid'),('-','sst_mgunity')),mathv('pboth',0),
        Cond(p10gt('pmega')+' '+p10gt('pickset')+' '+check('punit','>=',0)+' '+check('psigned','>=',0),mathv('pboth',1))]
    for j in range(3):
        w.append(mathv('pl'+str(j),0))
        for idx,t in enumerate(allocations,1):
            if t[j]:w.append(Cond(p10eq('bestcase',idx),mathv('pl'+str(j),t[j])))
    return w+[rd(k,2) for k in ['pspending','pcash','end_unity','punit','pdraw','mgvalue','supply']]
compare_steps=compare10()
cpage(606,'预算 · 哪些可以一起做？','Shared budget',[(
    gate,'已先扣月单 [Root.sst_pspending] 贸易额和冶金原料 [Root.sst_pdraw]。\\n\\n可加研究组（物 / 社 / 工） [Root.sst_pl0] / [Root.sst_pl1] / [Root.sst_pl2]，每月需 [Root.sst_costlab]，原料净余 [Root.sst_supply]。\\n法令月耗 [Root.sst_bill] 凝聚力、[Root.sst_overhead] 贸易额。巨构净值 [Root.sst_mgvalue] 贸易等值。\\n\\n'+z+'\\n法令详情页独立核算，以本页组合为准。', 'After orders [Root.sst_pspending] trade and [Root.sst_pdraw] forge input/mo.\\n\\nExtra research groups P/S/E [Root.sst_pl0] / [Root.sst_pl1] / [Root.sst_pl2]. Upkeep [Root.sst_costlab], available [Root.sst_supply]. Edicts [Root.sst_bill] unity, [Root.sst_overhead] trade/mo. Megaproject [Root.sst_mgvalue] trade equivalent.\\n'+e+' Standalone reports use their own budgets.') for gate,z,e in [
    (p10gt('pboth'),'两者共用凝聚力后期末还余 [Root.sst_punit]，仍需核实前置。','Joint ending unity [Root.sst_punit]. Verify prerequisites.'),
    (p10eq('pboth',0)+' '+p10gt('pmega')+' '+p10gt('pickset'),'两者同时开支会透支凝聚力，先择一。','Insufficient unity for both. Choose one.'),
    (p10or(p10eq('pmega',0),p10eq('pickset',0)),'尚无同时满足预算的法令与回本巨构。','No jointly funded edict and positive project.')]],compare_steps,[nav(609,'扣完买单后的法令组合','Edicts after orders'),science,B(631,'sst_tech10'),B(641,'sst_nav_641'),B(112,'sst_rank'),p10home,close])
p10ed=[]
for j,subset in enumerate([()]+subsets):
    z='、'.join(names09[n] for n in subset) or '没有可新增的组合'
    e=', '.join(english09[n] for n in subset) or 'No new edicts'
    p10ed.append((p10eq('pickset',j),z+'\\n\\n启动 [Root.sst_paid] 凝聚力。扣除拟购月单与新增法令后，月净凝聚力 [Root.sst_leftunity]，贸易额 [Root.sst_lefttrade]。未预支补贴带来的增产。\\n只推荐核对，开关由你决定。',e+'\\n\\nStartup [Root.sst_paid] unity. After purchases and new edicts, net unity [Root.sst_leftunity], trade [Root.sst_lefttrade]/mo. Future output excluded. Confirm yourself.'))
cpage(609,'法令组合 · 已扣月单','Edicts after orders',p10ed,compare_steps,[solver,p10compare,p10home,close])
cpage(607,'更多参谋','More reports',('未设置损失、没有近期记录的和平局按零损失推演。战争时无记录则按可识别舰型的样本。\\n\\n月单按实时报价和国内参考量限制，非保价。无报价绝不建议买入。估值缺报价时普通原料按 1、合金按 4。巨构凝聚力按 1 折算。\\n\\n独立分项页可能使用其他情景。只读建议，行动后请重算。','Peace with no history or preset assumes zero loss. War uses a sample if supported.\\n\\nOrders use quotes and domestic caps, with no price guarantee. Missing quotes disable orders. Valuation fallback 1 for basic inputs, 4 for alloys. Unity valued at 1 for projects.\\n\\nStandalone reports may use different assumptions. Refresh after acting.'),[],[warback,fleetback,strategy,B(621,'sst_nav_621'),B(631,'sst_tech10'),B(641,'sst_nav_641'),p10buy,p10yard,p10home,close])
cpage(608,'岗位与官员','Jobs and governors',[(p10gt('predeploy') if i else p10eq('predeploy',0),
    ('先看 §Y[event_target:sst_focus.GetName]§!。当地可核对 [Root.sst_predeploy] 冶金劳动力。' if i else '尚未发现同时有可用冶金空岗和失业人口的星球。')+'\\n\\n计划增配 [Root.sst_pwork]，本地空岗和失业人口重合上限合计 [Root.sst_pready]。仍需至少 [Root.sst_pneed]。人口资格和实际分配须复核。\\n建设中 [Root.sst_pbusy] 处。建筑学爱好者直属 [Root.sst_pchief] 处，建筑速度修正 +20 点。总督空缺 [Root.sst_padmin]。\\n仅检查现有岗位，不自动转岗。',
    ('Check §Y[event_target:sst_focus.GetName]§! with up to [Root.sst_predeploy] local matches.' if i else 'No local forge opening with unemployed workers found.')+'\\nNeed [Root.sst_pwork], local overlap up to [Root.sst_pready]. At least [Root.sst_pneed] more needed. Verify eligibility.\\nBuilding [Root.sst_pbusy], architectural interest [Root.sst_pchief] (+20 points), vacancies [Root.sst_padmin]. No assignments.') for i in (0,1)],p10work,[officers,p10mix,p10home,close])


# L4 stress result: the same total cost can fail before the final payment.
# Charge the full campaign in half the time. Keep prior proposed orders fixed.
def frontloaded10():
    w=plan_cash()+[mathv('bursthalf','sst_plan_months',('/',2)),
        mathv('burstdays','sst_ward',('*',2),('-','sst_effective')),low('burstdays')]
    for r in ('food','minerals','alloys','rare_crystals'):
        v='early_'+r
        w+=[mathv(v,'value:sst_flow_'+r,('+','sst_order_'+r),('*','sst_bursthalf'),('+','value:sst_stock_'+r))]
        if r in charge:w.extend([mathv('earlybill','sst_war'+charge[r],('*','sst_quarters')),sub(v,'sst_earlybill')])
    w+=[mathv('earlyout','sst_padded',('*','sst_bursthalf')),inc('early_alloys','sst_earlyout'),
        mathv('earlygap','sst_early_alloys',('*',-1)),low('earlygap'),
        mathv('earlyextra','sst_earlygap',('/','sst_py'),('/','sst_bursthalf')),ceil('earlyextra'),
        mathv('earlygoal','sst_pgroups',('+','sst_earlyextra')),
        mathv('earlydraw','sst_earlygoal',('*','sst_pb'),('*','sst_bursthalf')),
        Cond('is_catalytic_empire = yes',sub('early_food','sst_earlydraw'),sub('early_minerals','sst_earlydraw')),
        mathv('earlyraw','sst_early_minerals'),Cond('is_catalytic_empire = yes',mathv('earlyraw','sst_early_food')),
        mathv('earlystatus',0),Cond(p10gt('warn')+' '+p10eq('warx',0),mathv('earlystatus',1)),
        Cond(p10eq('earlystatus',1)+' '+p10gt('earlygap'),mathv('earlystatus',2)),
        Cond(p10gt('earlystatus')+' '+p10or(*[check(k,'<',0) for k in ['early_food','early_minerals','early_rare_crystals']]),mathv('earlystatus',3))]
    return w+[rd(k,2) for k in ('earlygap','early_food','early_minerals','early_rare_crystals','burstdays')]
earlytext=[(p10eq('earlystatus',0),'未设置可完整计价的战损。先选战损样本，再看提前补舰的压力。','Choose a fully priced loss scenario to compare concentrated losses.')]
for j,z,e in [(1,'原方案能付清前半程的合金。','Original plan covers early alloy bills.'),
              (2,'原方案在前半程少 [Root.sst_earlygap] 合金。','Original plan short [Root.sst_earlygap] alloys by midpoint.'),
              (3,'先保原料。按所需冶金量推演还有物资断供。原方案合金缺口 [Root.sst_earlygap]。','Secure inputs. Deficits remain even with the indicated forges. Original alloy gap [Root.sst_earlygap].')]:
    earlytext.append((p10eq('earlystatus',j),z+'\\n\\n总战损不变，前 [Root.sst_bursthalf] 月每季双倍，其后零损失。沿用月单，冶金立即投产。\\n\\n新增冶金从 [Root.sst_pgroups] 组提高到 [Root.sst_earlygoal] 组时，中点余矿 [Root.sst_early_minerals]、食物 [Root.sst_early_food]、水晶 [Root.sst_early_rare_crystals]。负数表示办不到。\\n前半程每季欠 [Root.sst_burstdays] 船坞日。只测前半程，过半后重算。',
        e+'\\nSame losses, double per quarter for [Root.sst_bursthalf] months, none later. Orders fixed, production immediate.\\n\\nNew forge groups [Root.sst_pgroups] → [Root.sst_earlygoal]. At midpoint minerals [Root.sst_early_minerals], food [Root.sst_early_food], crystals [Root.sst_early_rare_crystals]. Negatives are shortages. Yard-days short [Root.sst_burstdays]/quarter. Refresh at midpoint.'))
cpage(611,'如果战损集中在前半程？','What if losses come early?',earlytext,frontloaded10(),[modes,p10mix,p10yard,p10home,close])
