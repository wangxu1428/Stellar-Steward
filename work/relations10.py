"""National diplomacy, subject and federation projections. Loaded by modbuild."""
def _dp_number(src, key):
    m = re.search(r'(?m)^\s*'+re.escape(key)+r'\s*=\s*(-?[\d.]+)\s*$',src)
    if not m: raise ValueError('Unknown diplomacy value '+key)
    return float(m[1])

def _dp_data():
    deals = db('diplomacy_economy/00_diplomacy_economy.txt')
    rates = {}
    for key in ('federation','non_aggression_pact','defensive_pact','guarantee',
                'research_agreement','migration_pact','commercial_pact','waystation_pact'):
        rates[key] = _dp_number(bracket(bracket(deals,key),'upkeep'),'influence')
    law = db('federation_laws/02_fleet_contribution.txt')
    tiers = {}
    for name in re.findall(r'(?m)^(fleet_contribution_\w+)\s*=\s*\{',law):
        spec = bracket(law,name)
        if name == 'fleet_contribution_none':
            tiers[name] = (0,0,0)
            continue
        def constant(field):
            return _dp_number(law,re.search(field+r'\s*=\s*(@\w+)',spec)[1])
        tiers[name] = (round(100*constant('federation_fleet_contribution_factor'),4),
                       constant('federation_fleet_cap_add'),_dp_number(spec,'cohesion_growth'))
    defines = db('defines/00_defines.txt')
    proposal = _dp_number(defines,'AGREEMENT_PROPOSE_INFLUENCE_COST')
    delta = _dp_number(defines,'AGREEMENT_LOYALTY_DELTA_MULT')
    speed = _dp_number(defines,'RESEARCH_AGREEMENT_SPEED_MULT')
    terms = db('agreement_term_values/00_agreement_term_values.txt')
    advanced = bracket(bracket(terms,'resource_subsidies_advanced'),'resources')
    if not {'alloys','consumer_goods'} <= set(advanced.split()):
        raise ValueError('Check advanced-resource basket in subject agreements')
    # This is a what-if, not an assertion about the minimum negotiable increment.
    scenario = _dp_number(terms,'@set_factor_0')
    if not 0 < scenario <= 1: raise ValueError('Invalid agreement comparison rate')
    return rates,tiers,proposal,delta,speed,scenario

_dp_rates,_dp_tiers,_dp_proposal,_dp_delta,_dp_speed,_dp_scenario = _dp_data()

def _dp_federation():
    groups = defaultdict(list)
    for name,tier in _dp_tiers.items(): groups[tier].append(name)
    steps = [mathv('dpfed',1),Cond('federation = { federation_cohesion < 0 }',mathv('dplow',1))]
    for (pct,cap,cohesion),names in groups.items():
        gate = 'federation = { OR = { '+' '.join('has_federation_law = '+n for n in names)+' } }'
        steps.append(Cond(gate,block([mathv('dppct',pct),mathv('dpcap',cap),mathv('dpcoh',cohesion)])))
    free = {
        'm':'has_federation_perk = diplomacy_upkeep_1 has_federation_law = free_migration_yes',
        'r':'has_federation_perk = diplomacy_upkeep_1 has_federation_perk = research_federation_passive has_federation_law = research_pact_yes',
        'c':'has_federation_perk = trade_federation_passive has_federation_law = commercial_pact_yes'}
    for k,test in free.items():
        steps.append(Cond('federation = { OR = { '+test+' } }',mathv('dpfree'+k,1)))
    steps.append(Cond(check('dpfreec','=',1)+' has_nomads_dlc = yes',mathv('dpfreew',1)))
    return Cond('has_federation = yes',block(steps))

def _dp_deals():
    # every_relation yields the partner country. ROOT re-enters the payer.
    # PREV is its counterparty even for the unilateral guarantee.
    pairs = [
        ('dpsafe','has_non_aggression_pact','non_aggression_pact',''),
        ('dpdef','has_defensive_pact','defensive_pact',''),
        ('dpguar','is_guaranteeing','guarantee',''),
        ('dpres','has_research_agreement','research_agreement','r'),
        ('dpmig','has_diplo_migration_treaty','migration_pact','m'),
        ('dpcom','has_commercial_pact','commercial_pact','c'),
        ('dpway','has_waystation_pact','waystation_pact','w')]
    steps = [mathv(k,0) for k,_,_,_ in pairs]
    tests = []
    for k,trigger,fee,flag in pairs:
        charge = inc('dpdues',_dp_rates[fee])
        if flag:
            waiver = 'AND = { '+check('dpfree'+flag,'=',1)+' is_in_federation_with = prev }'
            if flag in ('c','w'): waiver += ' has_ascension_perk = ap_universal_transactions'
            charge = Cond('OR = { '+waiver+' }',inc('dpwaived',1),charge)
        tests.append(Cond(trigger+' = prev',inc(k,1)+' '+charge))
    steps.append('every_relation = { limit = { has_communications = root } root = { '+block(tests)+' } }')
    return steps

def relations10_calc():
    steps = [mathv('dp'+k,0) for k in (
        'best','count','saving','urgent','fed','low','cap','coh','freem','freer','freec','freew',
        'dues','waived','sub','own','spec','disloyal','need','left')]
    steps += [mathv('dppct',-1),_dp_federation(),*_dp_deals(),
        mathv('dpfees','sst_dpfed',('*',_dp_rates['federation']),('+','sst_dpdues')),
        mathv('dptotal','sst_dpfees',('*','sst_plan_months')),
        mathv('dpbank','value:sst_stock_influence'),mathv('dpnet','value:sst_flow_influence'),
        mathv('dpnext','sst_dpbank',('+','sst_dpnet')),
        mathv('dpend','sst_dpnet',('*','sst_plan_months'),('+','sst_dpbank')),
        Cond('is_subject = yes',block([mathv('dpown',1),Cond('is_specialist_subject = yes',inc('dpspec',1))])),
        'every_subject = { root = { '+inc('dpsub',1)+' } '+
            Cond('has_loyalty < 0','root = { '+inc('dpdisloyal',1)+' }')+' '+
            Cond('is_specialist_subject = yes','root = { '+inc('dpspec',1)+' }')+' }',
        mathv('dplinks','sst_dpsub',('+','sst_dpown')),
        mathv('dpcost',_dp_proposal,('-','sst_dpbank')),low('dpcost'),
        Cond(check('plan_gap','>',0)+' '+check('dplinks','>',0),
             block([mathv('dpneed','sst_plan_gap',('/',_dp_scenario)),'ceiling_variable = sst_dpneed']))]
    # A pact's base fee is not guaranteed spendable influence. In particular
    # diplomacy discounts and empire modifiers can absorb the full amount.
    review = ' '.join([check('dpfees','>',0),check('dpnet','<',0),check('dpend','<=',0)])
    steps.append(Cond(review,block([
        mathv('dpleft','sst_dpbank',('*',-1),('/','sst_dpnet')),
        'ceiling_variable = sst_dpleft',
        Cond(check('dpnext','<=',0),mathv('dpurgent',1))])))
    # Least to most urgent. Allow multiple independent checks, one headline.
    candidates = [
        (5,check('dppct','>',0)+' OR = { '+check('plan_mode','=',2)+' '+check('plan_gap','>',0)+' }'),
        (6,check('dpres','>',0)+' '+check('plan_mode','=',1)),
        (4,check('dplinks','>',0)+' '+check('plan_gap','>',0)),
        (3,check('dplow','=',1)),
        (2,check('dpdisloyal','>',0)),
        (1,review)]
    for key,gate in candidates:
        steps.append(Cond(gate,inc('dpcount',1)+' '+mathv('dpbest',key)))
    return steps

def _dp_pages():
    steps = plan10_inputs()+relations10_calc()
    home = B(601,'sst_plan_home')
    main = nav(621,'外交与协议','Foreign affairs')
    treaty = nav(622,'逐项核对协定','Pact costs')
    subject = nav(623,'附庸协议与缺口','Subject terms and shortfalls')
    fleet = nav(624,'联邦舰队与团结度','Federation fleet and cohesion')
    actions = [
        ('本期没有优先调整的外交事项。','No priority diplomatic change this period.'),
        ('按当前净额，约 [Root.sst_dpleft] 个月后影响力耗尽。先核对协议实际扣费，保留关键防御承诺。','Influence runs out in about [Root.sst_dpleft] months. Check actual fees and preserve vital defenses.'),
        ('先看负忠诚附庸的协议。检查整合、参战和税负，暂缓索取更多资源。','Inspect disloyal subjects first. Check integration, war terms and taxes before more demands.'),
        ('联邦团结度为负。先看能否指派行政官提升团结度，再讨论提高舰队分摊。','Cohesion is negative. Check whether an official can support cohesion before raising fleet contributions.'),
        ('核对高级资源条款能否补合金，同时核对消费品和忠诚代价。','Check advanced-resource terms for alloy relief and the effects on consumer goods and loyalty.'),
        ('核对联邦舰队分摊和建造权，避免把联邦舰容计为本国补舰能力。','Verify contributions and build rights. Keep federation capacity out of national replacement plans.'),
        ('对照研究选项检查协定覆盖，优先看伙伴已掌握的关键科技。','Check which key research options a partner already knows.')]
    cn = '\\n\\n需复核 [Root.sst_dpcount] 项　负忠诚附庸 [Root.sst_dpdisloyal]\\n影响力库存 [Root.sst_dpbank]　每月净额 [Root.sst_dpnet]\\n未来 [Root.sst_plan_months] 月，所列协议基准支出 [Root.sst_dptotal]。净额已含实际费用，未重复扣除。'
    en = '\\n\\nChecks [Root.sst_dpcount]   Disloyal subjects [Root.sst_dpdisloyal]\\nInfluence [Root.sst_dpbank]   Net [Root.sst_dpnet]/mo\\nListed base fees in [Root.sst_plan_months] months [Root.sst_dptotal]. Net already includes actual charges.'
    cpage(621,'外交与协议','Foreign affairs',[(check('dpbest','=',i),a+cn,b+en) for i,(a,b) in enumerate(actions)],
          steps,[treaty,subject,fleet,home,close])
    cpage(622,'协定 · 每月影响力','Pacts · Monthly influence',(
        '互不侵犯 [Root.sst_dpsafe]　共同防御 [Root.sst_dpdef]　我方保障独立 [Root.sst_dpguar]\\n科研 [Root.sst_dpres]　移民 [Root.sst_dpmig]　商业 [Root.sst_dpcom]　驿道 [Root.sst_dpway]\\n已按条款免单 [Root.sst_dpwaived] 项。双边基准 [Root.sst_dpdues]，含联邦共 [Root.sst_dpfees]。未计修正、特使及其他外交收支。\\n\\n'+f'科研协议基础速度加成 {_dp_speed*100:g}%，只看伙伴已掌握的科技。别按协议数叠加。取消前先查实际扣费。',
        'Nonaggression [Root.sst_dpsafe]   Defense [Root.sst_dpdef]   Guarantees given [Root.sst_dpguar]\\nResearch [Root.sst_dpres]   Migration [Root.sst_dpmig]   Trade [Root.sst_dpcom]   Wayline [Root.sst_dpway]\\nWaived [Root.sst_dpwaived]. Base [Root.sst_dpdues], with federation [Root.sst_dpfees]. Excludes modifiers, envoys and other costs.\\n\\n'+f'Base research bonus {_dp_speed*100:g}% for eligible techs known by a partner. Do not multiply by pact count. Check real fees before canceling.'),
        steps,[main,home,close])
    cn = f'\\n\\n若高级资源条款向本国改善 {_dp_scenario*100:g} 个百分点，补足月缺口 [Root.sst_plan_gap] 需要合金计费基数至少约 [Root.sst_dpneed]/月。消费品会联动。\\n提议基费 {_dp_proposal:g}，库存尚差 [Root.sst_dpcost]。另计忠诚变化绝对值 × {_dp_delta:g}。须核对条款范围、冷却与接受度，未计入产能。'
    en = f'\\n\\nA {_dp_scenario*100:g}-point shift towards us needs a monthly alloy basis of about [Root.sst_dpneed] for a gap of [Root.sst_plan_gap]. Consumer goods move too.\\nProposal base {_dp_proposal:g}, short by [Root.sst_dpcost] before {_dp_delta:g} × absolute loyalty change. Check limits, cooldown and acceptance. Nothing booked.'
    cpage(623,'附庸协议 · 谈判前','Subjects · Before negotiating',match_group([
        (check('dplinks','=',0),'没有宗主或直属附庸。当前缺口不能靠调整现有附庸协议补足。','No overlord or direct subjects. Existing subject agreements cannot cover this gap.'),
        (check('dpown','=',1),'本国为附庸。先看外交权限、能否减税或增补贴。专精关系 [Root.sst_dpspec]。'+cn,'We are a subject. Check diplomatic rights, tax relief or subsidies. Specialist ties [Root.sst_dpspec].'+en),
        ('always = yes','直属附庸 [Root.sst_dpsub]，专精 [Root.sst_dpspec]，负忠诚 [Root.sst_dpdisloyal]。负忠诚时先稳定关系。'+cn,'Subjects [Root.sst_dpsub], specialists [Root.sst_dpspec], disloyal [Root.sst_dpdisloyal]. Stabilize disloyal ties first.'+en)]),
        steps,[main,home,close])
    cpage(624,'联邦 · 法定分摊','Federation · Fleet law',match_group([
        (check('dpfed','=',0),'未加入联邦。补舰计划只计本国可用船坞。','Outside a federation. Plan replacements using national yards.'),
        (check('dppct','<',0),'未识别当前舰队法。请核对联邦界面，未假定分摊为零。','Fleet law unknown. Check the federation screen. No zero contribution assumed.'),
        ('always = yes','法定分摊 [Root.sst_dppct]%　联邦舰容上限加值 [Root.sst_dpcap]\\n此法对每月团结度的影响 [Root.sst_dpcoh]\\n\\n每 100 基础舰容名义分摊 [Root.sst_dppct]。主席特权、成员修正和上限可能改变结果。建舰前核对联邦舰队控制权和建造权。','Fleet share [Root.sst_dppct]%   Federation cap bonus [Root.sst_dpcap]\\nCohesion from this law [Root.sst_dpcoh]/mo\\n\\nNominal [Root.sst_dppct] per 100 naval capacity. President perks, member modifiers and caps may change results. Verify control and build rights.')]),
        steps,[main,home,close])

_dp_pages()
