# In-game calculator for every player empire. Source estimates never feed back into the actual modifier.
def own(test):return 'owner = { '+test+' }'
def match_group(rows):
    results=[];exclude=[]
    for cond,zh,en in rows:
        gate=cond+(' NOR = { '+' '.join('AND = { '+t+' }' for t in exclude)+' }' if exclude else '')
        results.append((gate,zh,en))
        exclude.append(cond)
    return results
def source_model():
    x=size_model()+[mathv('popmod','owner.modifier:empire_size_pops_mult',('*',100)),mathv('gap',100,('+','sst_popmod')),low('gap'),
          mathv('waste',-100,('-','sst_popmod')),low('waste'),
          mathv('tot',1,('+','owner.modifier:empire_size_mult')),low('tot'),
          mathv('people','owner.trigger:pop_amount'),
          mathv('perten','sst_gap',('*',0.5),('*','sst_tot')),
          mathv('rawpop','sst_people',('*',0.005),('*','sst_tot')),
          mathv('room','sst_size',('-',50)),low('room')]
    for minus in [5,10,25]:
        k='drop'+str(minus)
        x += [mathv(k,minus),Cond(check(k,'>','sst_gap'),mathv(k,'sst_gap')),
              'multiply_variable = { which = sst_'+k+' value = sst_rawpop } divide_variable = { which = sst_'+k+' value = 100 }',
              Cond(check(k,'>','sst_room'),mathv(k,'sst_room'))]
    x += [mathv('newtax','sst_taxable',('-','sst_drop10')),low('newtax'),
          mathv('newtech','sst_newtax',('*','sst_impact'),('*','sst_tech'),('*',0.002),('+',1)),
          mathv('better','sst_techmul',('/','sst_newtech'),('-',1),('*',100)),
          mathv('newtrad','sst_newtax',('*','sst_impact'),('*','sst_trad'),('*',0.002),('+',1)),
          mathv('tfrac','sst_newtrad',('/','sst_tradmul')),
          mathv('tcut',1,('-','sst_tfrac'),('*',100))]
    for k in ['popmod','gap','waste','perten','drop5','drop10','drop25','better','tcut']:x.append(rd(k,2))
    return x
zh='全国规模 §Y[Root.sst_size]§!　人口 [Root.sst_people]\\n人口规模净修正 §Y[Root.sst_popmod]%§!　距归零 [Root.sst_gap] 点　溢出 [Root.sst_waste] 点\\n每万人约计 [Root.sst_perten] 规模。\\n\\n追加减免 5 / 10 / 25 个百分点，预计各省\\n§G[Root.sst_drop5] / [Root.sst_drop10] / [Root.sst_drop25]§! 规模。减 10 点时等效科研 +[Root.sst_better]%，传统费用下降 [Root.sst_tcut]%。\\n'
en='Size [Root.sst_size], pops [Root.sst_people]. Net pop size [Root.sst_popmod]%.\\nGap [Root.sst_gap] pp. Excess [Root.sst_waste] pp. Size per 10k ~[Root.sst_perten].\\nSave [Root.sst_drop5]/[Root.sst_drop10]/[Root.sst_drop25] size for 5/10/25 pp. At 10 pp, science +[Root.sst_better]%, tradition costs down [Root.sst_tcut]%.\\n'
ret=B(7,L('sst_ret','回到规模优化','Size optimizer'))
link_sources=B(8,L('sst_sources','已生效来源与差额','Active sources'))
link_choices=B(9,L('sst_choices','当前文明还能补什么？','What can I add?'))
link_other=B(10,L('sst_other','比较其他减规模方案','Compare other savings'))
link_tenet=B(11,L('sst_tenet','思潮、信条与政体路径','Ethics, tenets and authority'))
zfoot='\\n边际估算未计物种、灵能亚群和单星差异。'
render(7,'帝国规模优化 · 人口','Population size',match_group([
 (check('gap','=',0),zh+'§G人口项已归零。§! 再堆只提供抵消未来加成的余量。请比较其他来源。'+zfoot,en+'Population term is zero. Compare other sources.'),
 (check('size','<=',100),zh+'目前没有超额费用。压低规模仍可能减少行星飞升费。'+zfoot,en+'No size surcharge. Lower size can reduce ascension costs.'),
 ('always = yes',zh+'净修正取自帝国，含模组生效的同类修正。'+zfoot,en+'Live modifier. Estimates ignore local and species effects.')]),source_model(),[B(12,L('sst_rank','本局优先方案','Rank my options')),link_sources,link_choices,link_other,link_tenet,back,close])
def val_if(k,choices):
    return [mathv(k,0)]+[Cond(own(t),mathv(k,v)) for t,v in choices]
def tenet(k,vals):
    return val_if(k,[(f'has_active_tenet = tenet_{k} get_tenet_tier = {{ tenet = tenet_{k} value = {i} }}',p) for i,p in enumerate(vals,1)])
def path_data():
    z=val_if('peace',[('has_ethic = ethic_'+s+'pacifist',n) for s,n in [('',10),('fanatic_',20),('absolute_',30)]])
    z+=val_if('dominion',[('has_menace_perk = menp_force_of_will_dominion',25)])
    z+=val_if('rule',[('has_tradition = tr_domination_finish is_wilderness_empire = no',5)])
    z+=val_if('bond',[('OR = { has_tradition = tr_harmony_kinship has_tradition = tr_synchronicity_kinship_gestalt }',5)])
    z+=val_if('psi',[('has_technology = tech_psionic_theory',5)])
    z+=val_if('purity',[('is_wilderness_empire = no has_purity_imperfection_remediation_tradition = yes',10)])
    z+=val_if('clone',[('has_authority = auth_democratic has_country_flag = bio_cloning',10)])
    z+=val_if('advanced',[('has_authority = auth_democratic OR = { has_country_flag = cyber_individualist has_country_flag = cyber_collectivist }',10),
             ('has_authority = auth_hive_mind has_country_flag = bio_mutation NOT = { has_origin = origin_evolutionary_predators }',10),
             ('has_authority = auth_machine_intelligence has_country_flag = driven_memory_aggregator',5)])
    z+=tenet('civility',[2.5,5,10])+tenet('pluralism',[7,15,30])
    z+=val_if('civic',[('OR = { has_valid_civic = civic_beacon_of_liberty has_valid_civic = civic_hive_subsumed_will has_valid_civic = civic_machine_ota_updates }',10)])
    z+=val_if('guard',[('OR = { '+' '.join('has_valid_civic = civic_'+i+'sovereign_guardianship' for i in ('','hive_','machine_','corporate_'))+' }',25)])
    z+=val_if('virt',[('has_tradition = tr_virtuality_2',10)])
    z+=[mathv('netpop','owner.modifier:empire_size_pops_mult',('*',-100)),mathv('seven',0,*[('+','sst_'+x) for x in ['peace','dominion','rule','bond','psi','purity','clone']]),
        mathv('rest','sst_netpop',('-','sst_seven'),*[('-','sst_'+x) for x in ['civility','pluralism','civic','guard','virt','advanced']]),rd('rest',2),rd('netpop',2)]
    return z
render(8,'人口规模 · 来源核对','Source audit',
 ('§Y减免按正数列出，单位为百分点§!\\n和平思潮 [Root.sst_peace]　威名统御 [Root.sst_dominion]　支配完成 [Root.sst_rule]\\n和谐或同调 [Root.sst_bond]　灵能理论 [Root.sst_psi]\\n纯净三阶段 [Root.sst_purity]　克隆民主 [Root.sst_clone]\\n以上七项合计 §G[Root.sst_seven]§!\\n\\n文明守序 [Root.sst_civility]　多元主义 [Root.sst_pluralism]　减负理念 [Root.sst_civic]\\n主权监护类 [Root.sst_guard]　虚拟传统 [Root.sst_virt]\\n其他净减免 [Root.sst_rest]　全国实际净减免 §Y[Root.sst_netpop]§!\\n负差额含增负或替换效果。候选和种族特质不加进总数。',
  'Reduction in percentage points\\nPacifist [Root.sst_peace], Dominion [Root.sst_dominion], Domination [Root.sst_rule], Kinship/Sync [Root.sst_bond], Psionic Theory [Root.sst_psi], Purity III [Root.sst_purity], Clone democracy [Root.sst_clone]. Sum [Root.sst_seven].\\nCivility [Root.sst_civility], Pluralism [Root.sst_pluralism], civic [Root.sst_civic], guardians [Root.sst_guard], virtual [Root.sst_virt].\\nOther net [Root.sst_rest]. Actual reduction [Root.sst_netpop].'),path_data(),[link_choices,link_tenet,ret,close])
loc['sstew.8.desc']=(loc['sstew.8.desc'][0].replace('虚拟传统 [Root.sst_virt]','虚拟传统 [Root.sst_virt]　其他进阶政体 [Root.sst_advanced]'),
                    loc['sstew.8.desc'][1].replace('virtual [Root.sst_virt]','virtual [Root.sst_virt], other authorities [Root.sst_advanced]'))
def eligible(k,t,points):
    return [mathv(k,0),Cond(own(t),mathv(k,points))]
def tree_gate(name):
    return 'OR = { num_tradition_categories < 7 has_tradition = tr_'+name+'_adopt }'
candidates9=source_model()+[
 *eligible('availpsi','NOR = { has_technology = tech_psionic_theory has_origin = origin_mindwardens } can_research_technology = tech_psionic_theory',5),
 *eligible('availdom','is_wilderness_empire = no NOT = { has_tradition = tr_domination_finish } '+tree_gate('domination'),5),
 *eligible('availkin','is_gestalt = no NOT = { has_tradition = tr_harmony_kinship } '+tree_gate('harmony'),5),
 *eligible('availsync','is_gestalt = yes NOT = { has_tradition = tr_synchronicity_kinship_gestalt } '+tree_gate('synchronicity'),5),
 *eligible('availcivic','is_hive_empire = yes is_nomadic = no NOT = { has_civic = civic_hive_subsumed_will }',10),
 *eligible('availota','is_machine_empire = yes is_nomadic = no NOT = { has_civic = civic_machine_ota_updates }',10),
 *eligible('availlib','has_authority = auth_democratic is_egalitarian = yes is_xenophobe = no NOR = { has_civic = civic_beacon_of_liberty has_civic = civic_crusader_spirit }',10),
 *eligible('availwill','has_ascension_perk = ap_force_of_will NOT = { has_menace_perk = menp_force_of_will_dominion }',25)]
z='§Y候选减免（百分点）§!　0 表示已取或未通过初筛。\\n灵能理论 [Root.sst_availpsi]　支配完成 [Root.sst_availdom]　'
ze='\\n意志之力五阶段 [Root.sst_availwill]\\n距零 [Root.sst_gap] 点。再减 5 / 10 点约省 [Root.sst_drop5] / [Root.sst_drop10] 规模。\\n\\n单项独立估算。传统槽、科技抽取、改革冷却、剧情及互斥请在原界面确认。'
eng='Candidate reductions (pp). 0 if already held or filtered. Psionic Theory [Root.sst_availpsi], Domination [Root.sst_availdom]. '
ee=' Dominion [Root.sst_availwill]. Gap [Root.sst_gap]. Verify slots, draws and reform restrictions.'
render(9,'减免候选 · 当前文明','Possible reductions',match_group([
 (check('gap','=',0),'人口项已经归零。优先检查殖民地、恒星系和区划。人口项的进一步减免不会让规模变成负数。','Already at zero. Compare colonies, systems and districts.'),
 (own('is_hive_empire = yes'),z+'同调·同步代理 [Root.sst_availsync]\\n意志整合 [Root.sst_availcivic]'+ze,eng+'Sync [Root.sst_availsync], Subsumed Will [Root.sst_availcivic].'+ee),
 (own('is_machine_empire = yes'),z+'同调·同步代理 [Root.sst_availsync]\\n空中下载升级 [Root.sst_availota]'+ze,eng+'Sync [Root.sst_availsync], OTA [Root.sst_availota].'+ee),
 (own('is_megacorp = yes'),z+'和谐·亲子联系 [Root.sst_availkin]\\n企业另查分部与殖民地成本。'+ze,eng+'Kinship [Root.sst_availkin]. Corporate branch costs matter.'+ee),
 ('always = yes',z+'和谐·亲子联系 [Root.sst_availkin]\\n自由灯塔 [Root.sst_availlib]'+ze,eng+'Kinship [Root.sst_availkin], Beacon of Liberty [Root.sst_availlib].'+ee)]),candidates9,[link_tenet,link_other,ret,close])
# Alternative options, ranked independently and clamped against both their category and the total floor.
def source_savings():
    w=source_model()+[mathv('worlds','owner.trigger:num_owned_planets'),mathv('stars','owner.trigger:controlled_systems'),
        mathv('colr',1,('+','owner.modifier:empire_size_colonies_mult')),low('colr'),
        mathv('sysr',1,('+','owner.modifier:empire_size_systems_mult')),low('sysr'),
        mathv('disr',1,('+','owner.modifier:empire_size_districts_mult')),low('disr'),
        mathv('branch',1,('+','owner.modifier:empire_size_branch_office_mult')),low('branch'),
        mathv('oneoffice','sst_branch',('*',5),('*','sst_tot')),
        mathv('oneworld','sst_colr',('*',20),('*','sst_tot')),
        mathv('onesystem','sst_sysr',('*','sst_tot')),
        mathv('onedist','sst_disr',('*',0.5),('*','sst_tot'))]
    for n,q,count,unit,rate in [('pref',0.25,'worlds',20,'colr'),('domain',0.25,'stars',1,'sysr'),('courc',0.15,'worlds',20,'colr'),('cours',0.15,'stars',1,'sysr')]:
        w+=[mathv(n,q),Cond(check(n,'>','sst_'+rate),mathv(n,'sst_'+rate)),mathv(n,'sst_'+n,('*','sst_'+count),('*',unit),('*','sst_tot'))]
    w += [mathv('cour','sst_courc',('+','sst_cours')),
          Cond(own('OR = { is_megacorp = yes has_ascension_perk = ap_imperial_prerogative is_nomadic = yes num_ascension_perks >= 8 }'),mathv('pref',0)),
          Cond(own('OR = { has_ascension_perk = ap_interstellar_dominion is_nomadic = yes num_ascension_perks >= 8 }'),mathv('domain',0)),
          Cond(own('OR = { has_tradition = tr_expansion_courier_network is_nomadic = yes AND = { num_tradition_categories >= 7 NOT = { has_tradition = tr_expansion_adopt } } }'),mathv('cour',0))]
    for k in ['pref','domain','cour']:
        w.extend([Cond(check(k,'>','sst_room'),mathv(k,'sst_room')),rd(k,2)])
    for k in ['oneoffice','oneworld','onesystem','onedist']:w.append(rd(k,3))
    return w
of='殖民地 [Root.sst_worlds]　恒星系 [Root.sst_stars]\\n§Y新增单位的规模成本§!\\n殖民地 [Root.sst_oneworld]　恒星系 [Root.sst_onesystem]　区划 [Root.sst_onedist]　分部 [Root.sst_oneoffice]\\n\\n§Y独立取得时可节省的规模§!\\n中央特权 [Root.sst_pref]　星际主权 [Root.sst_domain]　快递网络 [Root.sst_cour]\\n'
oend='\\n0 含已取得、初筛排除或无收益。未计单星修正及机会成本。'
oe='Colonies [Root.sst_worlds], systems [Root.sst_stars]. Per new colony [Root.sst_oneworld], system [Root.sst_onesystem], district [Root.sst_onedist], office [Root.sst_oneoffice].\\nPotential savings [Root.sst_pref] Prerogative, [Root.sst_domain] Dominion, [Root.sst_cour] Courier Network.\\n'
compare=[(own('is_nomadic = yes'),'游牧文明的这三项没有常规减规模效果。请查本族群的实际净修正和方舟升级条件。','Nomadic variants lack these standard savings.'),
         (check('size','<=',50),of+'已达规模下限 50。'+oend,oe+'At the floor of 50.')]
for k,cnk,enk in [('cour','快递网络','Courier Network'),('pref','中央特权','Imperial Prerogative'),('domain','星际主权','Interstellar Dominion')]:
    compare.append((' '.join([check(k,'>',0)]+[check(k,'>=','sst_'+j) for j in ['cour','pref','domain'] if j!=k]),of+'§G三者中先考察'+cnk+'。§!'+oend,oe+'Consider '+enk+' first.'))
compare.append(('always = yes',of+'可继续比较本星飞升。'+oend,oe+'Consider ascension.'))
render(10,'规模优化 · 其他来源','Other size sources',match_group(compare),source_savings(),[B(5,'sst_cost'),ret,back,close])
custodian='has_force_of_will_dlc = yes exists = ideology ideology = { is_ideology_custodian = prev }'
def next_tenet():
    work=[mathv('roomc',0),mathv('roomp',0)]
    for slot,(c,p) in enumerate([(2.5,7),(5,15),(10,30)]):
        work.append(Cond(own(custodian+' num_active_tenets = '+str(slot)),block([
            Cond(own('NOT = { has_active_tenet = tenet_civility }'),mathv('roomc',c)),
            Cond(own('ideology = { has_ethic = ethic_xenophile } NOT = { has_active_tenet = tenet_pluralism }'),mathv('roomp',p))])))
    return work
ten=path_data()+next_tenet()
zc='文明守序已减 [Root.sst_civility] 点，多元主义已减 [Root.sst_pluralism] 点。\\n下一槽若抽到，分别可减 [Root.sst_roomc] / [Root.sst_roomp] 点。二选一，0 表示初筛未通过。\\n'
ec='Civility [Root.sst_civility] pp, Pluralism [Root.sst_pluralism] pp. Next slot if offered [Root.sst_roomc] / [Root.sst_roomp] pp. Choose one.\\n'
render(11,'进阶路线 · 先核条件','Conditional paths',match_group([
 (own('has_force_of_will_dlc = no'),'本局没有意志之力内容。信条和威名统御不计作可用来源。请看当前文明的传统、政体和科技候选。','Force of Will unavailable. Check traditions, authority and technology.'),
 (own('NOT = { exists = ideology }'),'当前没有意识形态。文明守序最高可减 10 点，威名统御减 25 点，但都不能直接计入本局。','No ideology. Civility and Dominion are conditional.'),
 (own('NOT = { ideology = { is_ideology_custodian = prev } }'),zc+'你没有编撰权。已享受的减免按现值计算，未获得的信条不列入组合。',ec+'Only the custodian can select a tenet.'),
 (own('num_active_tenets >= 3'),zc+'三槽已满，不假定能免费修订。文明守序在第一、二、三槽对应 2.5、5、10 点，不能叠加。',ec+'Slots full. No free amendments assumed. Civility gives 2.5, 5 or 10 pp by slot.'),
 (own('is_gestalt = yes'),zc+'格式塔优先检查同调与本政体理念。常规和平思潮、和谐和克隆民主不作为通用推荐。信条以本局槽位和条件为准。',ec+'Gestalt. Consider your own civics and Synchronicity.'),
 ('always = yes',zc+'纯粹和平主义本身减 30 点。意志之力五阶段的威名统御减 25 点。\\n纯净第三阶段需拿到修复瑕疵，克隆民主还需和谐多元制。思潮、信条与政体能否共存须按本局条件核实。',ec+'Absolute Pacifist gives 30 pp, Dominion 25. Purity stage III needs its tradition. Clone democracy needs the advanced authority. Check compatibility.')]),ten,[link_sources,link_choices,ret,close])
