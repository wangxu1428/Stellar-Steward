"""One optional domestic transfer. A proposal only, never part of the parent ledger."""
def _mv_constants():
    defines=db('defines/00_defines.txt')
    variables=db('scripted_variables/00_scripted_variables.txt')
    rules=db('game_rules/00_rules.txt')
    for name in ('can_pop_group_auto_migrate','can_colony_auto_migrate','can_resettle_pop_group',
                 'can_resettle_colony','can_country_resettle','is_organic_pop_group'):
        if not bracket(rules,name):raise ValueError('Check migration rule '+name)
    bulk=int(_dp_number(defines,'POP_BULK_UNIT_SIZE'))
    if bulk!=100:raise ValueError('Reconcile labor unit and resettlement unit before building')
    standard=db('inline_scripts/pop_categories/resettlement_costs.txt')
    waivers=re.findall(r'has_valid_civic\s*=\s*(\w+)',standard)
    if not waivers or '@resettlement_energy' not in standard or '@resettlement_unity' not in standard:
        raise ValueError('Recheck standard resettlement fees')
    return (bulk,_dp_number(defines,'HABITABILITY_AUTO_MIGRATION'),
            _dp_number(defines,'RESETTLE_UNEMPLOYED_BASE_RATE'),
            round(1+_dp_number(defines,'MIN_ECONOMIC_MODIFIER_MULT'),5),
            _dp_number(variables,'@resettlement_energy'),_dp_number(variables,'@resettlement_unity'),
            _dp_number(variables,'@resettlement_energy_reduced'),waivers)

_mvunit,_mvhab,_mvrate,_mvfloor,_mvebase,_mvubase,_mvslave,_mvwaive=_mv_constants()
_mvcolony=('is_colony = yes is_controlled_by = owner has_ground_combat = no has_orbital_bombardment = no '
           'is_under_colonization = no NOR = { has_modifier = planet_culture_shock is_planet_class = pc_cosmogenesis_world }')
_mvhands='OR = { is_unemployed = yes is_pop_category = civilian is_pop_category = maintenance_drone }'
_mvstandard=('civilian','maintenance_drone','specialist','worker','ruler','complex_drone','simple_drone')
_mvsearch=8

def _mv_countries():
    # Keep both starting cash and closing reserves after the chosen bundle.
    # Food also has a front-loaded checkpoint when the war scenario is active.
    return [mathv('mvbanke','value:sst_stock_energy'),_wlcap('mvbanke','end_energy'),
        mathv('mvbanku','value:sst_stock_unity'),Cond(p10gt('jed'),sub('mvbanku','sst_paid')),
        Cond(p10gt('jmega'),sub('mvbanku','sst_mgunity')),_wlcap('mvbanku','jbalance_unity'),
        mathv('mvdelay',1),mathv('mvspan','sst_plan_months',('-','sst_mvdelay')),low('mvspan'),
        mathv('mvwant','sst_mvspan',('*','sst_pb')),mathv('mvraw','sst_end_minerals'),
        mathv('mvhalf','sst_jearlyf',('-','sst_jflfood')),
        Cond(p10gt('jmega'),sub('mvhalf','sst_mgfood')),
        mathv('mvmiduse','sst_jhalf',('-','sst_mvdelay'),('*','sst_pb')),low('mvmiduse'),
        mathv('mvmidok',1),
        Cond('is_catalytic_empire = yes',block([mathv('mvfood',1),mathv('mvraw','sst_jbalance_food'),
            Cond(p10gt('jwar')+' '+check('mvhalf','<','sst_mvmiduse'),mathv('mvmidok',0))])),
        Cond('OR = { has_policy_flag = resettlement_allowed is_gestalt = yes has_ascension_perk = ap_cosmogenesis }',mathv('mvpolicy',1)),
        Cond('OR = { is_country_type = default is_country_type = awakened_fallen_empire }',mathv('mvdom',1)),
        Cond('OR = { '+' '.join('has_valid_civic = '+k for k in _mvwaive)+' }',mathv('mvfree',1)),
        Cond('is_gestalt = yes',mathv('mvdrone',1))]

def _mv_pair():
    # Only a colony with no complete unemployed group can be the target.
    # No proposal already made by the local matcher can consume its opening.
    target=(_mvcolony+' sst_domestic_pause = no num_unemployed < 100 free_housing >= 100 '
            'habitability = { who = event_target:sst_mvpop.species value >= '+str(_mvhab)+' } '
            'OR = { AND = { root = { '+p10eq('mvdrone',0)+' } has_available_jobs = foundry } '
            'AND = { root = { '+p10eq('mvdrone',1)+' } has_available_jobs = fabricator } }')
    accept=[mathv('mvpair',1),mathv('mvbest','sst_mvscore'),
        mathv('mvmanual','sst_mvcman'),mathv('mvauto','sst_mvcauto'),mathv('mvok','sst_mvcok'),
        mathv('mve','sst_mvce'),mathv('mvu','sst_mvcu'),mathv('mveta','sst_mvctime',('*','sst_mvcauto')),
        mathv('mvknown','sst_mvcknown'),mathv('mvslots','sst_mvopen'),mathv('mvgroup','sst_mvsize'),
        'event_target:sst_mvprobe = { save_event_target_as = sst_mvfrom }',
        'prev = { save_event_target_as = sst_mvto }']
    # Rank affordable manual, then an automatic candidate, then an unverified
    # pair. Among equally eligible transfers choose lower fees componentwise.
    better=p10or(check('mvscore','>','sst_mvbest'),
        check('mvscore','=','sst_mvbest')+' '+p10gt('mvcknown')+' '+check('mvce','<=','sst_mve')+' '+
        check('mvcu','<=','sst_mvu')+' '+p10or(check('mvce','<','sst_mve'),check('mvcu','<','sst_mvu')))
    trial=[Cond(p10gt('mvdrone'),mathv('mvopen','prev.value:sst_wlopen_fabricator'),
                   mathv('mvopen','prev.value:sst_wlopen_foundry')),
        mathv('mvscore',1,('+','sst_mvcman'),('+','sst_mvcknown')),
        Cond(p10gt('mvcok'),inc('mvscore',8)),Cond(p10gt('mvcauto'),inc('mvscore',4)),
        Cond(check('mvopen','>=',100)+' '+better,block(accept))]
    dest=['root = { '+mathv('mvcauto',0)+' }',
          Cond('can_colony_receive_auto_migration = yes','root = { '+mathv('mvcauto','sst_mvleave')+' }'),
          'root = { '+block(trial)+' }']
    return 'every_owned_planet = { limit = { '+target+' } '+block(dest)+' }'

def _mv_groups():
    # Read population-specific modifiers, never add the empire modifier again.
    price=[mathv('mvfactor',1,('+','prev.modifier:pop_resettlement_cost_mult')),
        mathv('mvorganic','prev.modifier:pop_organic_resettlement_cost_mult'),
        mathv('mvcknown',0),mathv('mvcman',0),mathv('mvleave',0),
        mathv('mvce',0),mathv('mvcu',0),mathv('mvcok',0)]
    known='OR = { '+' '.join('is_pop_category = '+k for k in _mvstandard)+' }'
    manual=('NOR = { has_trait = trait_pathogenic_genes has_trait = trait_self_modified } '
            'OR = { is_shackled_robot = yes root = { '+p10gt('mvpolicy')+' } root = { '+p10gt('mvdoom')+' } }')
    affordable=' '.join([p10gt('mvcman'),p10gt('mvcknown'),check('mvce','<=','sst_mvbanke'),
        check('mvcu','<=','sst_mvbanku'),check('mvwant','<=','sst_mvraw'),p10gt('mvmidok'),p10eq('warx',0)])
    compute=[low('mvfactor',_mvfloor),mathv('mvce','sst_mvce',('*','sst_mvfactor')),
        mathv('mvcu','sst_mvcu',('*','sst_mvfactor')),Cond(affordable,mathv('mvcok',1)),_mv_pair()]
    use=['save_event_target_as = sst_mvpop','root = { '+inc('mvtries',1)+' '+block(price)+' }',
        Cond('is_organic_species = yes','root = { '+inc('mvfactor','sst_mvorganic')+' }'),
        Cond(known,'root = { '+block([mathv('mvcknown',1),mathv('mvce',_mvebase),
            Cond(p10eq('mvfree',0),mathv('mvcu',_mvubase))])+' }'),
        Cond('is_pop_category = slave_unemployment','root = { '+block([mathv('mvcknown',1),mathv('mvce',_mvslave)])+' }'),
        Cond(manual,'root = { '+mathv('mvcman','sst_mvcknown')+' }'),
        Cond('NOT = { has_trait = trait_rooted } OR = { root = { OR = { is_gestalt = yes is_synthetic_empire = yes } } '
             'NOT = { has_migration_control = { type = yes } } }',
             'root = { '+mathv('mvleave','sst_mvsourceauto')+' }'),
        'root = { '+block(compute)+' }']
    willing=(_mvhands+' is_sapient = yes is_being_purged = no is_being_assimilated = no has_virtual_species_trait = no '
             'OR = { AND = { root = { '+p10eq('mvdrone',0)+' } can_work_specific_job = foundry } '
             'AND = { root = { '+p10eq('mvdrone',1)+' } can_work_specific_job = fabricator } } '
             'root = { '+check('mvtries','<',_mvsearch)+' }')
    return ('every_owned_pop_group = { limit = { '+willing+' } root = { '+
            mathv('mvsize','prev.trigger:pop_group_size')+' } '+
            Cond('root = { '+check('mvsize','>=',100)+' }',block(use))+' }')

def move13_calc(*,search_all=False):
    names='pair manual auto ok known e u eta slots group tries best food policy dom free drone gain feed'.split()
    steps=[mathv('mv'+k,0) for k in names]+_mv_countries()
    # Disjoint sets by construction: donor has no local openings at all,
    # receiver has a complete opening. Keep at least 100 sapient pops behind.
    donor=(_mvcolony+' sst_domestic_pause = no free_jobs <= 0 '
           'NOT = { has_modifier = paragon_origin_reformists } NOR = { '+
           ' '.join('has_available_jobs = '+j for jobs in _wljobs.values() for j in jobs)+' } '
           'sapient_pop_amount >= 200 root = { '+check('mvtries','<',_mvsearch)+' }')
    home=['save_event_target_as = sst_mvprobe',
        'root = { '+block([mathv('mvdoom',0),mathv('mvsourceauto',0),mathv('mvctime',0),
            mathv('mvrate',1,('+','prev.modifier:planet_resettlement_unemployed_mult'),('*',_mvrate))])+' }',
        Cond('is_doomsday_planet = yes','root = { '+mathv('mvdoom',1)+' }'),
        Cond('OR = { is_capital = yes colony_age > 60 } root = { '+p10gt('mvdom')+' '+p10gt('mvrate')+' }',
             'root = { '+block([mathv('mvsourceauto',1),mathv('mvctime',100,('/','sst_mvrate')),ceil('mvctime')])+' }'),
        _mv_groups()]
    steps += [Cond('always = yes' if search_all else p10gt('wlneeda'),'every_owned_planet = { limit = { '+donor+' } '+block(home)+' }'),
        Cond(p10gt('mvok'),block([mathv('mvgain','sst_mvspan',('*','sst_py')),mathv('mvfeed','sst_mvwant')])),
        mathv('mvleft','sst_jbalance_alloys',('+','sst_mvgain'),('*',-1)),low('mvleft'),
        mathv('mvbalance','sst_mvraw',('-','sst_mvfeed')),
        mathv('mvstatus',0)]
    for idx,guard in [(1,p10eq('wlneeda',0)),(2,p10eq('mvpair',0)),(3,p10gt('mvok')),
                      (4,p10gt('mvauto')),(5,p10gt('mvmanual')), (6,'always = yes')]:
        steps.append(Cond(p10eq('mvstatus',0)+' '+guard,mathv('mvstatus',idx)))
    return steps

def _mv_pages():
    main=nav(911,'跨星补岗','Resettlement')
    home=B(901,'sst_long_home')
    fee=nav(912,'迁移费用与时间','Costs and timing')
    flow=nav(913,'合金缺口与原料','Alloy and input balances')
    plan=jsteps+move13_calc()
    labels=[('本地分配后没有待补的冶金组。','No outstanding forge staffing request.'),
        ('未找到可核对的来源和目的地。','No matching pair found.'),
        ('手动迁移通过可见政策与预算检查。先核对游戏报价和目的地岗位。','Visible rules and budget permit manual transfer. Verify price and target job.'),
        ('可观察自然迁移，迁移管制和最终去向由游戏判定。','Automatic migration may be possible. Controls and destination are game decisions.'),
        ('手动政策通过，现有预算、战损或原料检查未通过。','Manual rules pass but costs, loss data or inputs block this plan.'),
        ('无法确认迁移资格。检查政策与人口类别。','Eligibility uncertain. Check policy and pop category.')]
    pair='§Y[event_target:sst_mvfrom.GetName]§! → §Y[event_target:sst_mvto.GetName]§!\\n'
    stats='来源人口组 [Root.sst_mvgroup] 人，目标冶金空岗 [Root.sst_mvslots]。\\n'
    counts='Source group [Root.sst_mvgroup], forge openings [Root.sst_mvslots].\\n'
    cn='\\n\\n试算 100 人，仅选无本地空岗的来源与有冶金整组空岗、住房及至少 20% 宜居度的目的地。最多核对 8 个合格人口组。不会自动移民。'
    en='\\n\\n100 people. No home openings, one vacant forge group, housing and at least 20% habitability at destination. Up to 8 candidate groups. No transfer executed.'
    cpage(911,'跨星补岗 · 冶金','Resettlement · Forges',[(p10eq('mvstatus',i),(pair+stats if i>=3 else '')+zh+cn,(pair+counts if i>=3 else '')+eng+en)
        for i,(zh,eng) in enumerate(labels,1)],plan,[fee,flow,home,close])
    cpage(912,'迁移 · 费用与时间','Resettlement costs',match_group([
        (p10eq('mvpair',0),'未匹配到可比较的人口组。','No matched group to price.'),
        (p10eq('mvknown',0),'特殊人口类别，手动费用未知。切勿按免费计算。','Special category. Unknown fee, no free transfer assumed.'),
        ('always = yes','按人口类别和修正估价，手动迁移耗能量 [Root.sst_mve]、凝聚力 [Root.sst_mvu]。手动初筛 [Root.sst_mvmanual]，预算通过 [Root.sst_mvok]，自然迁移候选 [Root.sst_mvauto]。1 是，0 否。\\n\\n自然迁移若独占来源吞吐约 [Root.sst_mveta] 个月，0 为无估值。不能指定去向。手动预留 1 月后投产。','Manual estimate from category and modifiers, energy [Root.sst_mve], unity [Root.sst_mvu]. Rules [Root.sst_mvmanual], funded [Root.sst_mvok], auto candidate [Root.sst_mvauto]. 1 yes, 0 no.\\n\\nAuto at full source rate [Root.sst_mveta] months, 0 unknown. Destination uncertain. Manual assumes a one-month delay.')]),plan,[main,flow,home,close])
    cpage(913,'补岗 · 组合后的库存','Staffing · Portfolio balances',match_group([
        (p10eq('mvok',0),'手动方案未通过。未计额外产出，保持原订单与组合。期末仍缺合金 [Root.sst_mvleft]。','Manual plan unavailable. No gain credited. Orders and bundle unchanged. Closing alloy gap [Root.sst_mvleft].'),
        ('always = yes','保留现有组合和计划月单。单独试算手动迁入 100 人，投产 [Root.sst_mvspan] 月，增产合金 [Root.sst_mvgain]，耗原料 [Root.sst_mvfeed]，期末余料 [Root.sst_mvbalance]。催化用食物，其余用矿物。期末合金缺口 [Root.sst_mvleft]。\\n\\n基础配方，未计迁出损失、宜居度和效率变化。','Keep the bundle and orders. Moving 100 people separately gives [Root.sst_mvspan] production months, +[Root.sst_mvgain] alloys, [Root.sst_mvfeed] inputs. Closing inputs [Root.sst_mvbalance]. Catalytic uses food, otherwise minerals. Alloy gap [Root.sst_mvleft].\\n\\nBase recipes. Excludes forgone output, habitability and efficiency changes.')]),plan,[main,fee,home,close])

_mv_pages()
