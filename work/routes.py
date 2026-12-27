# Model the individual effects against the current empire. Rank their marginal relief, not the sum of mutually exclusive paths.
def limit_savings(k):
    return [low(k),Cond(check(k,'>','sst_room'),mathv(k,'sst_room')),rd(k,2)]
w=source_savings()+candidates9[len(source_model()):]+[mathv('dists','owner.value:sst_total_districts')]
for k,q,count,unit,rate in [('world25',.25,'worlds',20,'colr'),('nano',.50,'worlds',20,'colr'),('star25',.25,'stars',1,'sysr'),('depot',.15,'dists',.5,'disr'),('wild',.05,'dists',.5,'disr')]:
    w.extend([mathv(k,q),Cond(check(k,'>','sst_'+rate),mathv(k,'sst_'+rate)),mathv(k,'sst_'+k,('*','sst_'+count),('*',unit),('*','sst_tot'))])
w += [mathv('corp','sst_world25',('+','sst_cours')),mathv('pop25',25),Cond(check('pop25','>','sst_gap'),mathv('pop25','sst_gap')),
      mathv('will','sst_pop25',('*','sst_rawpop'),('/',100),('+','sst_star25')),
      mathv('state',0),Cond(check('tot','>',0),mathv('state','sst_size',('*',.05),('/','sst_tot')))]
w.extend([mathv('vp',10),Cond(check('vp','>','sst_gap'),mathv('vp','sst_gap')),
          mathv('vcol',2,('+','owner.modifier:empire_size_colonies_mult')),low('vcol'),
          mathv('vcost','sst_vcol',('-','sst_colr'),('*','sst_worlds'),('*',20),('*','sst_tot')),
          mathv('vnet','sst_vp',('*','sst_rawpop'),('/',100),('-','sst_vcost')),*limit_savings('vnet')])
for k in ['corp','will','state','depot','wild','nano','world25']:w+=limit_savings(k)
w.extend(next_tenet())
for k,tier in [('civility','sst_roomc'),('pluralism','sst_roomp')]:
    n=k+'more'
    w.extend([mathv(n,tier),Cond(check(n,'>','sst_gap'),mathv(n,'sst_gap')),
              mathv(n,'sst_'+n,('*','sst_rawpop'),('/',100)),*limit_savings(n)])
options12=[
('drop5',check('availpsi','>',0),'灵能理论　人口 −5 点','Psionic Theory, pops −5 pp'),
('drop5',check('availkin','>',0),'和谐 · 亲子联系　人口 −5 点','Harmony, Kinship −5 pp'),
('drop5',check('availsync','>',0),'同调 · 同步代理　人口 −5 点','Synchronicity −5 pp'),
('drop5',check('availdom','>',0),'完成支配　人口 −5 点','Finish Domination, pops −5 pp'),
('cour','','扩张 · 快递网络　殖民地与星系各 −15 点','Courier Network, colonies and systems −15 pp'),
('world25',own('is_nomadic = yes NOT = { has_tradition = tr_expansion_colonization_fever } '+tree_gate('expansion')),'扩张 · 方舟舰队　殖民地 −25 点','Ark fleets, colonies −25 pp'),
('depot',own('is_machine_empire = yes NOT = { has_tradition = tr_domination_imperious_architecture } '+tree_gate('domination')),'支配 · 模块化仓库　区划 −15 点','Modular Depot, districts −15 pp'),
('wild',own('is_wilderness_empire = yes NOT = { has_tradition = tr_domination_finish } '+tree_gate('domination')),'完成支配　区划 −5 点','Finish Domination, districts −5 pp'),
('nano',own('has_tradition = tr_nanotech_adopt NOT = { has_tradition = tr_nanotech_finish }'),'完成纳米科技　殖民地 −50 点','Finish Nanotech, colonies −50 pp'),
('state',own('has_paragon_dlc = yes NOT = { has_tradition = tr_statecraft_finish } '+tree_gate('statecraft')),'完成治国　总规模修正 −5 点','Finish Statecraft, overall size −5 pp'),
('pref','','中央特权　殖民地 −25 点','Imperial Prerogative, colonies −25 pp'),
('domain','','星际主权　星系 −25 点','Interstellar Dominion, systems −25 pp'),
('corp',own('is_megacorp = yes is_nomadic = no NOR = { has_civic = civic_private_prospectors '+' '.join('has_civic = civic_'+p+'guided_sapience' for p in ['','hive_','machine_','corporate_'])+' }'),'民营勘探者　殖民地 −25、星系 −15 点','Private Prospectors, colonies −25 and systems −15 pp'),
('drop10',check('availcivic','>',0),'蜂巢 · 意志整合　人口 −10 点','Subsumed Will, pops −10 pp'),
('drop10',check('availota','>',0),'机械 · 空中下载升级　人口 −10 点','OTA Updates, pops −10 pp'),
('drop10',check('availlib','>',0),'自由灯塔　人口 −10 点','Beacon of Liberty, pops −10 pp'),
('civilitymore','','下一槽若出现文明守序　人口 −[Root.sst_roomc] 点','Civility if offered, −[Root.sst_roomc] pp'),
('pluralismmore','','下一槽若出现多元主义　人口 −[Root.sst_roomp] 点','Pluralism if offered, −[Root.sst_roomp] pp'),
('will',check('availwill','>',0),'意志之力 · 威名统御　人口与星系各 −25 点','Dominion, pops and systems −25 pp'),
('vnet',own('has_tradition = tr_virtuality_adopt NOT = { has_tradition = tr_virtuality_2 }'),'数据驱动逻辑循环　人口 −10、殖民地 +100 点','Data-Driven Logic Loops, pops −10 and colonies +100 pp'),
('depot',own('is_hive_empire = yes has_tradition = tr_cybernetics_adopt NOT = { has_tradition = tr_cybernetics_augmentation_overload } OR = { has_machine_age_dlc = no has_country_flag = cybernetics_traditions_unlocked }'),'义体 · 突触子例程　区划 −15 点','Synaptic Sub-Processing, districts −15 pp')]
w+=[mathv('record',0),mathv('best',0)]
rows=[(check('best','=',0),'§Y本轮没有正收益的单项候选。§!\\n当前规模 [Root.sst_size]，人口项距归零 [Root.sst_gap] 点。\\n\\n先看扩张门槛。若边际产出已达标，可保留现有国策和传统，继续发展。高于门槛时，也可从高人口星球比较飞升。','No positive single candidate. Check growth thresholds and compare ascension on developed worlds.')]
for idx,(k,gate,cn,eng) in enumerate(options12,1):
    w.append(Cond(gate+' '+check(k,'>','sst_record'),block([mathv('best',idx),mathv('record','sst_'+k)])))
    rows.append((check('best','=',idx),
       '§Y优先核实　'+cn+'§!\\n按本局现有数量折算，规模约从 [Root.sst_size] 降至 §G[Root.sst_after]§!，省 [Root.sst_record]。\\n\\n产出不变时，等效科研提升 [Root.sst_gain]%，传统费用下降 [Root.sst_save]%。\\n\\n仅按单项节省排序，同分取首项。未计取得成本、地方与物种修正。请核实科技抽取、槽位、互斥和改革条件。',
       'Check '+eng+'. Size ~[Root.sst_size] to [Root.sst_after], saving [Root.sst_record]. Science +[Root.sst_gain]%, tradition cost −[Root.sst_save]%. Ranked by size saved only. Check eligibility and opportunity costs.'))
w+=[mathv('after','sst_size',('-','sst_record')),mathv('reduced','sst_after',('-',100)),low('reduced'),
    mathv('nexttech','sst_reduced',('*','sst_impact'),('*','sst_tech'),('*',.002),('+',1)),
    mathv('gain','sst_techmul',('/','sst_nexttech'),('-',1),('*',100)),
    mathv('nexttrad','sst_reduced',('*','sst_impact'),('*','sst_trad'),('*',.002),('+',1)),
    mathv('save','sst_nexttrad',('/','sst_tradmul'),('-',1),('*',-100)),rd('gain',2),rd('save',2)]
link13=B(13,L('sst_growth','扩张门槛与惩罚','Growth and penalties'))
link14=B(14,L('sst_combo','帮我配到人口零规模','Plan a zero-pop-size route'))
plan_size_steps=[a.replace('owner = {','AND = {').replace('owner.','') for a in w]
render(12,'本局优先方案 · 单项比较','Ranked options',rows,w,[link14,link13,link_choices,link_other,ret,close])
g=size_model()+[mathv('space',100,('-','sst_size')),low('space'),
    mathv('future','sst_size',('+',10),('-',100)),low('future'),
    mathv('light','sst_impact',('-',0.25)),low('light')]
for k in ['tech','trad']:
    g+=[mathv('need'+k,'sst_future',('*','sst_impact'),('*','sst_'+k),('*',.002),('+',1),('/','sst_'+k+'mul'),('-',1),('*',100)),rd('need'+k,2),
        mathv('ease'+k,'sst_taxable',('*','sst_light'),('*','sst_'+k),('*',.002),('+',1),('/','sst_'+k+'mul'),('-',1),('*',-100)),rd('ease'+k,2)]
    g.append(rd(k+'pct',2))
z13='当前规模 [Root.sst_size]　免罚余量 [Root.sst_space]\\n规模带来的科技费用 +[Root.sst_techpct]%，传统费用 +[Root.sst_tradpct]%。\\n\\n若有效规模再增 10，维持当前进度所需的各类科研增幅约 §Y[Root.sst_needtech]%§!，可用于传统的凝聚力增幅约 §Y[Root.sst_needtrad]%§!。\\n\\n'
e13='Size [Root.sst_size]. Free room [Root.sst_space]. Science cost +[Root.sst_techpct]%, traditions +[Root.sst_tradpct]%. To absorb 10 more size, grow each science by [Root.sst_needtech]% and available unity by [Root.sst_needtrad]%. '
render(13,'扩张门槛 · 收支平衡','Break-even growth',match_group([
   (check('size','<=',100),z13+'优先填补现有岗位。余量内扩张不会提高这两项费用，行星飞升仍需单算。',e13+'Use vacancies. Growth within free room leaves these costs unchanged.'),
   (check('impact','=',0),z13+'规模惩罚已抵消。比较新增产出与维护费，飞升仍看规模本身。',e13+'Penalty offset. Compare output to upkeep.'),
   (own('is_hive_empire = yes NOT = { has_civic = civic_hive_divided_attention }'),z13+'核实一心多用。惩罚减 25 点，约省现有科技费用 [Root.sst_easetech]%、传统费用 [Root.sst_easetrad]%。规模本身与飞升费用不变。',e13+'Check Divided Attention. Science cost −[Root.sst_easetech]%, traditions −[Root.sst_easetrad]%. Size itself is unchanged.'),
   ('always = yes',z13+'新项目若达不到目标，先填补现有岗位或提高既有产出。若能超过目标，规模增大也可加快进度。此处只比较规模影响。',e13+'Below target, fill vacancies first. Above target, growth can accelerate progress.')]),
   g,[B(12,'sst_rank'),ret,close])
exec(compile((home/'combo.py').read_text(encoding='utf8'),'combo.py','exec'))
# Reuse the exact same maths and localization for countries with no suitable colony.
for page in events.copy():
    if int(re.search(r'id = sstew\.(\d+)',page).group(1))<7:continue
    page='\n'.join(line for line in page.splitlines() if not re.search(r'option = \{ name = (sst_back|sst_cost) ',line))
    page=page.replace('carrier_event = {','country_event = {').replace('trigger = { exists = owner owner = { is_ai = no } }','trigger = { is_ai = no }')
    page=page.replace('owner = {','AND = {').replace('owner.','')
    assert not re.search(r'\bowner\b',page)
    events.append(re.sub(r'id = sstew\.(\d+)',lambda m:'id = sstew.'+str(100+int(m.group(1))),page))
L('edict_sst_empire_report','智能托管 · 帝国规模优化','Stellar Steward · Empire size')
L('edict_sst_empire_report_desc','按当前帝国的规模与修正比较发展方向。免费，一天后自动结束。','Compare options against your current empire. Free, expires after one day.')
L('sst_read_tt','打开规模报告，不变更国策或下单。','Open the report without reforming or trading.')
emit('common/edicts/sst_steward.txt','''
sst_empire_report = {
    length = 1
    icon = "GFX_edict_type_policy"
    resources = { category = edicts }
    potential = { is_ai = no }
    effect = {
        custom_tooltip = sst_read_tt
        hidden_effect = { country_event = { id = sstew.112 } }
    }
    ai_weight = { weight = 0 }
}
''')
