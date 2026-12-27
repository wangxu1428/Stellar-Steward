"""Build-time catalog, read-only country menus and local governor comparisons."""
def cpage(i,title,eng,descs,steps,options):
    render(i,title,eng,descs,steps,options)
    events[-1]=events[-1].replace('carrier_event = {','country_event = {').replace('trigger = { exists = owner owner = { is_ai = no } }','trigger = { is_ai = no }')
def national_size():return [x.replace('owner.','') for x in size_model()]
L('edict_sst_strategy','智能托管 · 文明与发展','Stellar Steward · Strategy')
L('edict_sst_strategy_desc','核对本局路线、总督和科研，按资源约束比较法令组合。','Compare paths, governors, research and affordable edict combinations.')
L('sst_read_strategy','只读推演。免费，一天后到期。','Read-only. Free for one day.')
emit('common/edicts/sst_strategy.txt','''sst_strategy = {
    length = 1
    icon = "GFX_edict_type_policy"
    resources = { category = edicts }
    potential = { is_ai = no }
    effect = { custom_tooltip = sst_read_strategy hidden_effect = { country_event = { id = sstew.501 } } }
    ai_weight = { weight = 0 }
}''')
strategy=nav(501,'文明与发展','Strategy')
profile=nav(502,'起源与生效理念','Origin and active civics')
paths=nav(504,'本局飞升路线','Ascension paths')
combined=nav(515,'先补舰，还是扩科研？','Forges and research');virt=nav(505,'虚拟 · 多一颗星值吗？','Virtual colonies')
officers=nav(506,'官员与总督','Governor candidates')
focus=nav(507,'虚拟政策 · 科研与凝聚力','Virtual policies')
solver=nav(510,'法令组合 · 在预算内比较','Edict combinations')
science=nav(512,'三系科研与扩张成本','Research and expansion')
# Retain definition IDs and numeric facts only. All primary display names use the installed locale.
from shipdb import var as vanilla_nums
def catalog(folder,prefix):
    definitions={}
    for path in sorted((game/'common'/folder).glob('*.txt')):
        raw=db(folder+'/'+path.name)
        for k in re.findall(r'(?m)^('+prefix+r'_\w+)\s*=\s*\{',raw):
            assert k not in definitions,k
            body=bracket(raw,k)
            direct=''
            for x in re.finditer(r'(?m)^\s*modifier\s*=\s*\{',body):
                before=body[:x.start()]
                if before.count('{')==before.count('}'):
                    direct=bracket(body[x.start():],'modifier');break
            parsed={}
            for key,v in re.findall(r'(?m)^\s*(\w+)\s*=\s*([@\w.\-]+)',direct):
                try:parsed[key]=float(vanilla_nums.get(v,v))
                except ValueError:pass
            definitions[k]=(path.name,parsed)
    return definitions
civics=catalog('governments/civics','civic')
origins09=catalog('governments/civics','origin')
authorities=catalog('governments/authorities','auth')
assert (len(civics),len(origins09),len(authorities))==(292,80,8)
locset=None
for lang09 in ['simp_chinese','english']:
    labels=set()
    for f09 in (game/'localisation'/lang09).rglob('*.yml'):
        labels.update(re.findall(r'(?m)^\s*((?:civic|origin|auth|mod|MOD)_\w+)\s*:',f09.read_text('utf-8-sig',errors='replace')))
    locset=labels if locset is None else locset&labels
def tag(k):return '$'+k+'$' if k in locset else k
labels09={
 'empire_size_pops_mult':('全国人口规模','Pop size'), 'empire_size_colonies_mult':('殖民地规模','Colony size'),
 'empire_size_districts_mult':('区划规模','District size'),'empire_size_systems_mult':('星系规模','System size'),
 'empire_size_penalty_mult':('规模惩罚','Size effect'),'empire_size_mult':('帝国规模','Empire size'),
 'all_technology_research_speed':('研究速度','Research speed'),'planet_jobs_produces_mult':('岗位产出','Job output'),
 'country_unity_produces_mult':('凝聚力产出','Unity'),'planet_jobs_unity_produces_mult':('岗位凝聚力','Job unity'),
 'edicts_upkeep_mult':('法令维护','Edict upkeep'),'edicts_cost_mult':('法令启动','Edict cost'),
 'country_edict_fund_add':('法令经费','Edict fund'),'starbase_shipyard_build_speed_mult':('造舰速度','Ship build speed'),
 'planet_jobs_upkeep_mult':('岗位维护','Job upkeep'),'planet_jobs_alloys_produces_mult':('岗位合金','Job alloys'),
 'planet_jobs_worker_produces_mult':('劳工产出','Worker output'),'country_naval_cap_mult':('海军容量','Naval cap'),
 'planet_jobs_specialist_produces_mult':('专家产出','Specialist output'),'pop_growth_speed':('人口增长','Growth'),
 'country_resource_max_add':('库存上限','Storage'),'planet_stability_add':('稳定度','Stability'),
 'country_leader_pool_size':('领袖池','Leader pool'),'species_leader_exp_gain':('领袖经验','Leader experience'),
 'planet_jobs_minerals_produces_mult':('岗位矿物','Job minerals'),'planet_jobs_food_produces_mult':('岗位食物','Job food'),
 'planet_jobs_energy_produces_mult':('岗位能量','Job energy'),'planet_jobs_trade_produces_mult':('岗位贸易','Job trade'),
 'ships_upkeep_mult':('舰船维护','Ship upkeep'),'ships_cost_mult':('舰船费用','Ship cost')}
labels09.update({
 'planetary_ascension_cost_mult':('行星飞升费用','Planet ascension cost'),
 'planetary_ascension_effect_mult':('行星飞升效果','Planet ascension effects'),
 'tradition_cost_empire_size_mult':('规模对传统费用影响','Size effect on traditions'),
 'tech_cost_empire_size_mult':('规模对科研费用影响','Size effect on technology'),
 'num_tech_alternatives_add':('科研选项','Research alternatives'),
 'planet_building_build_speed_mult':('建筑建造速度','Building speed'),
 'planet_structures_cost_mult':('行星设施费用','Planet structure cost'),
 'planet_structures_upkeep_mult':('行星设施维护','Planet structure upkeep'),
 'country_megastructure_build_cap_add':('巨构并建上限','Megastructure build cap'),
 'starbase_shipyard_build_cost_mult':('船坞造舰费用','Shipyard cost'),
 'ship_speed_mult':('舰船速度','Ship speed'),'ship_fire_rate_mult':('射速','Fire rate'),
 'planet_pop_assembly_mult':('人口组装','Pop assembly'),'logistic_growth_mult':('人口增长','Logistic growth'),
 'planet_storm_devastation_mult':('风暴破坏','Storm devastation'),'country_naval_cap_add':('海军容量','Naval cap'),
 'science_ship_survey_speed':('调查速度','Survey speed'),'leaders_upkeep_mult':('领袖维护','Leader upkeep'),
 'envoys_add':('特使','Envoys'),'intel_encryption_add':('加密','Encryption'),'intel_decryption_add':('破译','Decryption'),
 'diplo_weight_mult':('外交权重','Diplomatic weight'),'army_damage_mult':('陆军伤害','Army damage'),
 'leader_lifespan_mult':('领袖寿命','Leader lifespan'),'country_scientist_cap_add':('科学家容量','Scientist cap'),
 'country_official_cap_add':('官员容量','Official cap'),'country_commander_cap_add':('指挥官容量','Commander cap')})
for token09 in sorted({k for _,v in list(civics.values())+list(origins09.values()) for k in v}):
    if token09.endswith(('_mult','_add')) and token09 not in labels09:
        for label in ('mod_'+token09,'MOD_'+token09.upper()):
            if label in locset:
                labels09[token09]=(tag(label),tag(label))
                break
def highlights(values,lang):
    out=[]
    for k,pair in labels09.items():
        if k not in values:continue
        n=values[k];txt=f'{n:+g}' if k.endswith('_add') or k=='country_leader_pool_size' else f'{100*n:+g}%'
        out.append(pair[lang]+' '+txt)
    return (' / '.join(out[:4]) if out else ('本页没有可单列的直接修正。条件效果看本局净值。','No direct value in this model. Check active totals.')[lang])
def identity():
    calc=national_size()+[mathv('worlds','trigger:num_owned_planets'),mathv('valid',0),rd('techpct',2),rd('tradpct',2)]
    calc.extend(Cond('has_valid_civic = '+k,inc('valid',1)) for k in civics)
    texts=[]
    for key,(_,v) in list(authorities.items())+[('',('',{}))]:
        test='has_authority = '+key if key else 'NOR = { '+' '.join('has_authority = '+k for k in authorities)+' }'
        texts.append((test,(tag(key) if key else '其他政体')+'　殖民地 [Root.sst_worlds]　生效理念 [Root.sst_valid]\\n规模 [Root.sst_size]　科技费用 +[Root.sst_techpct]%　传统费用 +[Root.sst_tradpct]%\\n月净凝聚力 [Root.sst_net]\\n\\n先核对路线，再按岗位、收入和战损比较法令。数字已包含生效修正，来源说明不重复加算。',
        (tag(key) if key else 'Other authority')+'   Colonies [Root.sst_worlds]   Active civics [Root.sst_valid]\\nSize [Root.sst_size]   Tech +[Root.sst_techpct]%   Traditions +[Root.sst_tradpct]%\\nNet unity [Root.sst_net]\\n\\nCheck paths, staffed jobs and edict budgets. Active totals count each effect once.'))
    cpage(501,'智能托管 · 文明与发展','Strategy',texts,calc,[profile,paths,science,solver,officers,B(112,'sst_rank'),warback,close])
    texts=[];buttons=[];infos=[]
    for key,(_,v) in origins09.items():
        texts.append(('has_origin = '+key,'§Y'+tag(key)+'§!\\n'+highlights(v,0)+'\\n\\n下方仅列本局生效理念。此处不评估创建帝国时的可选性。',tag(key)+'\\n'+highlights(v,1)+'\\nSelect an active civic. Creation eligibility is separate.'))
    texts.append(('NOR = { '+' '.join('has_origin = '+k for k in origins09)+' }','未匹配本版起源。仍可按实际修正计算。','Unknown origin. Active modifiers still apply.'))
    for n,(key,(_,v)) in enumerate(civics.items(),1):
        buttons.append(B(503,L('sst_civic'+str(n),tag(key)),'set_variable = { which = ssw_civic value = '+str(n)+' }','has_valid_civic = '+key))
        infos.append((check('selected','=',n),tag(key)+'\\n'+highlights(v,0)+'\\n\\n全国人口规模修正 [Root.sst_pmod]%，殖民地规模修正 [Root.sst_cmod]%。这两项是当前总值。不会将理念贡献再加一次。',tag(key)+'\\n'+highlights(v,1)+'\\n\\nActive empire totals, pop size [Root.sst_pmod]%, colony size [Root.sst_cmod]%. No double counting.'))
    cpage(502,'本局起源与理念','Origin and active civics',texts,[],buttons+[strategy,close])
    infos.append((check('selected','=',0),'选择一项生效理念。','Select an active civic.'))
    cpage(503,'理念 · 直接修正与总值','Civic effects and totals',infos,[mathv('selected',0),
       Cond('is_variable_set = ssw_civic',mathv('selected','ssw_civic')+' clear_variable = ssw_civic'),
       mathv('pmod','modifier:empire_size_pops_mult',('*',100)),mathv('cmod','modifier:empire_size_colonies_mult',('*',100))],[profile,strategy,close])
identity()
route_defs=['virtuality','modularity','nanotech','cloning','purity','mutation','genetics','cybernetics','cybernetics_assimilator','synthetics','psionics','psionics_shroud']
def eligibility(k):
    return compact(bracket(db('tradition_categories/01_'+k+'.txt'),'potential'))
track_calc=[]
for j,t in enumerate(route_defs):
    field09='path'+str(j)
    track_calc += [mathv(field09,0),Cond(eligibility(t),mathv(field09,1)),
                   Cond('has_tradition = tr_'+t+'_adopt',mathv(field09,2)),
                   Cond('has_tradition = tr_'+t+'_finish',mathv(field09,3))]
def pathlines(zh):
    names=['虚拟','模块','纳米','克隆','纯净','变异','基因','义体','同化','合成','灵能','天幕灵能'] if zh else ['Virtual','Modular','Nano','Clones','Purity','Mutation','Genetic','Cyber','Assimilator','Synth','Psionic','Shroud']
    return '\\n'.join('   '.join(names[j]+' [Root.sst_path'+str(j)+']' for j in range(i,i+3)) for i in range(0,12,3))
cpage(504,'飞升 · 这局还能走什么？','Ascension filters',(
   '0 未通过传统树条件　1 初筛通过　2 已采纳　3 已完成\\n'+pathlines(True)+'\\n初筛检查传统树的显示条件。还要核对天赋、局势、槽位和采纳要求。\\n纳米完成后殖民地规模修正 −50%，模块化完成后岗位维护 −15%。比较虚拟时还要算星球数量。',
   '0 hidden   1 passes category   2 adopted   3 complete\\n'+pathlines(False)+'\\nCheck perks, situation, slots and adoption requirements separately. Nanotech completion cuts colony size by 50 points. Modularity cuts job upkeep by 15 points.'),track_calc,[nav(516,'本局分支 · 规模与例外','Path trade-offs'),virt,focus,science,strategy,close])
# Virtuality expansion frontier in equal base workforce units, no assumption that all output is virtual.
vsteps=national_size()+[mathv('n','trigger:num_owned_planets'),mathv('wf','sst_n',('*',-10),('+',75)),mathv('wfnext','sst_wf',('-',10)),
    mathv('venergy','sst_n',('*',.1)),mathv('vnext','sst_venergy',('+',.1)),
    mathv('newcol',1,('+','modifier:empire_size_colonies_mult')),low('newcol'),
    mathv('spread',1,('+','modifier:empire_size_mult')),low('spread'),
    mathv('colcost','sst_newcol',('*',20),('*','sst_spread')),
    mathv('beyond','sst_size',('+','sst_colcost'),('-',100)),low('beyond'),
    mathv('tomorrow','sst_beyond',('*',.002),('*','sst_impact'),('*','sst_tech'),('+',1)),
    mathv('nowwf','sst_wf',('+',100)),mathv('thenwf','sst_wfnext',('+',100)),mathv('threshold',-1),
    Cond(check('thenwf','>',0)+' '+check('n','>',0),block([
       mathv('threshold','sst_nowwf',('*','sst_tomorrow'),('/','sst_techmul'),('/','sst_thenwf'),('-',1),('*','sst_n'),('*',100)),rd('threshold',2)])),
    rd('colcost',2),rd('venergy',1),rd('vnext',1)]
vtext='\\n殖民地 [Root.sst_n]，合格数字人口的额外劳动力 [Root.sst_wf]% → [Root.sst_wfnext]%。能量维护系数 [Root.sst_venergy] → [Root.sst_vnext]。\\n沿用本局修正，单算新殖民地规模 +[Root.sst_colcost]。要维持科研进度，新星基础科研岗位需约为旧星平均的 [Root.sst_threshold]%（−1 不适用）。\\n假设科研全部来自同质虚拟岗位。未计人口、区划、其他劳动力修正、空岗和维护。'
veng='\\nColonies [Root.sst_n]. Eligible digital workforce [Root.sst_wf]% to [Root.sst_wfnext]%. Upkeep coefficient [Root.sst_venergy] to [Root.sst_vnext].\\nCurrent modifiers, colony alone +[Root.sst_colcost] size. Need [Root.sst_threshold]% of average base research jobs to break even (−1 N/A). All science modeled as equal digital jobs. Excludes pops, districts and other adjustments.'
cpage(505,'虚拟 · 扩张临界点','Virtual expansion',match_group([(t,z+vtext,e+veng) for t,z,e in [
 ('has_tradition = tr_virtuality_1','已点簇集能力。仅数字化二阶段人口计劳动力。','Clustered Capacity. Digital tier 2 only.'),
 ('has_tradition = tr_virtuality_adopt','已采纳，尚无簇集能力。以下为对照。','Adopted, before clustering. Preview.'),
 (eligibility('virtuality')+' has_country_flag = virtuality_traditions_unlocked','初筛和局势标记已满足。以下为对照。','Category and unlock flag pass. Preview.'),
 (eligibility('virtuality'),'传统树初筛通过，尚缺解锁标记。以下为对照。','Potential only, missing unlock flag.'),
 ('always = yes','本局未通过虚拟传统树初筛。以下只作对照。','Path filtered out. Illustration only.')]]),vsteps,[focus,paths,science,strategy,close])
cpage(507,'虚拟政策 · 比较切换代价','Virtual policy trade-offs',match_group([
    (test,title+'\\n科研重心改凝聚力重心，三系岗位科研修正各降 130 个百分点，岗位凝聚力修正升 130 个百分点。反向切换则相反。\\n领袖重心改为科研或凝聚力重心，所选项修正升 130 个百分点，内阁有效等级修正降 3。\\n这是岗位修正的差，不代表全国净产同比变化。采纳虚拟另有冶金合金产出 −15%。',title2+'\\nResearch to unity shifts job modifiers by −130 points for each science and +130 for unity. From leader focus, the chosen field gains 130 points at a cost of 3 council skill. These are job modifiers. Virtual adoption also reduces metallurgist alloy output 15 points.') for test,title,title2 in [
    ('has_policy_flag = virtuality_research_focus_flag','当前科研重心','Current research focus'),
    ('has_policy_flag = virtuality_unity_focus_flag','当前凝聚力重心','Current unity focus'),
    ('has_policy_flag = virtuality_leader_focus_flag','当前领袖重心','Current leader focus'),
    ('always = yes','未检测到虚拟政策，以下只作比较。','No active virtual policy. Illustration only.')]]),[],[virt,paths,strategy,close])
branchcalc=national_size()+[mathv('percol',1,('+','modifier:empire_size_colonies_mult')),low('percol'),
    mathv('perdistrict',1,('+','modifier:empire_size_districts_mult')),low('perdistrict'),
    mathv('totalfactor',1,('+','modifier:empire_size_mult')),low('totalfactor'),
    mathv('colgrowth','sst_percol',('*',20),('*','sst_totalfactor')),
    mathv('distgrowth','sst_perdistrict',('*',.5),('*','sst_totalfactor')),
    mathv('tenmore','sst_distgrowth',('*',10),('+','sst_colgrowth')),
    mathv('taxnext','sst_size',('+','sst_tenmore'),('-',100)),low('taxnext'),
    mathv('gaptech','sst_taxnext',('-','sst_taxable'),('*',.2),('*','sst_impact'),('*','sst_tech'),('/','sst_techmul')),
    mathv('gapunity','sst_taxnext',('-','sst_taxable'),('*',.002),('*','sst_impact'),('*','sst_trad'),('/','sst_tradmul'),('*','sst_net')),low('gapunity')]
branchcalc+=[rd(x,2) for x in ['colgrowth','distgrowth','tenmore','gaptech','gapunity']]
commonz='\\n本局新增一殖民地约 +[Root.sst_colgrowth] 规模，每区划约 +[Root.sst_distgrowth]。新星加十区划约 +[Root.sst_tenmore]，每系科研需增长 [Root.sst_gaptech]%，月净凝聚力需增 [Root.sst_gapunity] 才持平。\\n固定当前修正，不含人口、星系和行星飞升。'
commone='\\nOne colony +[Root.sst_colgrowth] size, district +[Root.sst_distgrowth]. With ten districts +[Root.sst_tenmore], break even at +[Root.sst_gaptech]% per science and +[Root.sst_gapunity] net monthly unity. Current modifiers, before pops, systems or ascension.'
cpage(516,'本局分支 · 扩张代价','Expansion by path',match_group([(t,z+commonz,e+commone) for t,z,e in [
    ('is_wilderness_empire = yes','荒野适用共生智能。支配完成减区划规模，纯净的修复瑕疵分支提高行星扩张尺寸上限 5，不能再算人口减免。克隆可关注生物学研究，变异可关注可用性状。','Wilderness. Domination reduces district size. Purity raises the expansion size cap by 5 instead of granting a pop discount. Check cloning for biology, mutation for traits.'),
    ('OR = { is_machine_empire = yes is_individual_machine = yes }','机械路线单独比较。虚拟二阶人口规模 −10 点，殖民地规模 +100 点。采纳时冶金合金产出 −15 点。纳米完成减殖民地规模，模块化完成减岗位维护。只对初筛通过的路线继续核对。','Machine candidates. Virtuality II changes pop size by −10 points and colony size by +100. Adoption reduces metallurgist alloy output 15 points. Compare nanotech expansion with modular upkeep.'),
    ('has_psionic_ascension = yes','灵能路线请区分人口规模和规模惩罚。前者只改人口分项，后者影响科研和传统费用。具体修正查看帝国规模优化。','Psionic path. Distinguish population size from the cost penalty. Check active effects in the size report.'),
    ('has_genetic_ascension = yes','基因路线区分传统分支与高级政体。纯净的人口减免只在对应分支生效。克隆的民主制修正不能套用到其他政体。','Genetic path. Check the actual Purity branch. A democratic cloning authority discount is not universal.'),
    ('always = yes','以本局实际修正衡量扩张。先区分规模来源，再核对采纳条件。其他模组的条件效果可能改变结果。','Compare expansion using current modifiers. Check adoption gates and conditional effects separately.')]]),branchcalc,[paths,science,B(112,'sst_rank'),strategy,close])
exec(compile((home/'advisors.py').read_text(encoding='utf8'),'advisors.py','exec'))
