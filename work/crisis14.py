"""Read-only 4.6.2 Contingency advice. Loaded by modbuild after joint13."""
cq14_areas=('physics','engineering','society')
cq14_resources={'a':'alloys','e':'energy','f':'food','m':'minerals','c':'rare_crystals'}
cq14_motes='OR = { has_technology = tech_mine_volatile_motes has_technology = tech_volatile_motes has_country_flag = has_market_access }'
cq14_ghost='OR = { '+' '.join('has_global_flag = ghost_signal_'+str(i)+'_flag' for i in range(2,6))+' }'

def crisis14_calc():
    """Shared supplies and phase. No daily/quarterly handler, global scan or card pool."""
    w=[mathv('cq'+v,0) for v in ('phase','war','bio','focus','fit','std')]
    w+=[Cond('country_uses_bio_ships = yes',mathv('cqbio',1)),
        Cond('uses_standard_ship_sizes = yes country_uses_bio_ships = no',mathv('cqstd',1)),
        mathv('cqused','trigger:used_naval_capacity_integer'),mathv('cqcap','trigger:max_naval_capacity'),
        mathv('cqroom','sst_cqcap',('-','sst_cqused'))]
    for n,flag in enumerate(('is_at_war = yes','has_global_flag = ai_ghost_signal',
            'has_global_flag = ai_invasion_ongoing',
            'has_global_flag = ai_invasion_ongoing has_global_flag = first_machine_world_destroyed',
            'has_global_flag = ai_invasion_defeated'),1):
        w.append(Cond(flag,mathv('cqphase',n)))
    w.append(Cond(p10gt('cqphase')+' '+check('cqphase','<',5),mathv('cqwar',1)))
    for k,r in cq14_resources.items():
        w.extend([mathv('cq'+k,'value:sst_flow_'+r),mathv('cqend'+k,'value:sst_in_six_'+r)])
    # Distinguish current reserves from projected streams. One modeled hull is a price reference only.
    w.extend([mathv('cqnowa','value:sst_stock_alloys'),mathv('cqnowc','value:sst_stock_rare_crystals'),
              mathv('cqprice','sst_cqnowa',('/',1509)),low('cqprice'),floor('cqprice'),
              mathv('cqcrystals','sst_cqnowc',('/',3.75)),low('cqcrystals'),floor('cqcrystals'),
              mathv('cqclose','sst_cqprice'),Cond(check('cqcrystals','<','sst_cqclose'),mathv('cqclose','sst_cqcrystals'))])
    # Order by imminent service disruption, then construction bottleneck.
    tests=[p10eq('cqphase',5),check('cqende','<',0),check('cqendf','<',0),
        check('cqendm','<',0),check('cqenda','<',0),p10gt('cqcap')+' '+check('cqroom','<=',0),
        check('cqa','<=',0),p10gt('cqbio')+' '+check('cqf','<=',0),
        p10gt('cqstd')+' NOT = { has_technology = tech_cruisers }',
        p10gt('cqbio')+' is_beastmasters_empire = no has_biogenesis_dlc = yes NOT = { has_technology = tech_harbingers }',
        p10gt('cqwar'),'always = yes']
    for n,test in enumerate(tests,1):
        w.append(Cond(p10eq('cqfocus',0)+' '+test,mathv('cqfocus',n)))
    # Strongest applicable direction, independent of full section, reactor and order validation.
    bio=p10gt('cqbio')+' is_beastmasters_empire = no has_biogenesis_dlc = yes '
    ordinary=p10gt('cqstd')+' has_technology = tech_cruisers '
    fits=[bio+'has_technology = tech_harbingers has_technology = tech_strike_craft_1 has_technology = tech_swarmer_missiles_1',
          bio+'has_technology = tech_harbingers',bio,
          p10gt('cqstd')+' has_technology = tech_battleships has_technology = tech_arc_emitter_1',
          ordinary+'has_technology = tech_swarmer_missiles_1',
          ordinary+'has_technology = tech_disruptors_2 '+check('cqnowc','>=',3.75),
          ordinary+'has_technology = tech_disruptors_1',ordinary,p10gt('cqstd')]
    for n,test in enumerate(fits,1):
        w.append(Cond(p10eq('cqfit',0)+' '+test,mathv('cqfit',n)))
    return w

def cq14_topics(area):
    # Explicit ordinal preferences, not fitted probabilities. First listed breaks a tie.
    out=[]
    def add(keys,prep,fight,cn,en,urgent='',extra=''):
        for short in keys.split():
            key='tech_'+short
            t=tech12_rows[dt12_index[key]]
            assert (t['area']==area or short.startswith('strike_craft_')) and t['weight']>0 and t['cost']>0,key
            assert not t['conditional_zero'] or key=='tech_alloys_1',key
            gate=[dt12_gate(dt12_index[key]),extra,'can_research_technology = '+key,
                  'NOR = { has_technology = '+key+' is_researching_technology = '+key+' }']
            gate.extend('has_technology = '+k for k in t['pre'])
            gate.extend('OR = { '+' '.join('has_technology = '+k for k in options)+' }' for options in t['anypre'])
            out.append((key,' '.join(filter(None,gate)),prep,fight,cn,en,urgent))
    std=p10gt('cqstd')
    bio=p10gt('cqbio')+' is_beastmasters_empire = no has_biogenesis_dlc = yes'
    if area=='physics':
        add('power_plant_2',35,30,'先补能量，避免舰队维护拖垮电网。','Shore up energy for fleet upkeep.',check('cqende','<',0))
        add('administrative_ai self_aware_logic',95,55,'打通战斗电脑前置，兼顾研究。','Unlock combat computer prerequisites and research bonuses.')
        add('combat_computers_1 combat_computers_2',84,96,'优先非智能电脑。检查幽灵信号下的射速和追踪。','Prefer non-sapient computers. Check Ghost Signal penalties.',cq14_ghost)
        add('fusion_power cold_fusion_power antimatter_power',89,85,'给护盾和武器留电力。换装前看净功率。','Leave power for shields and weapons. Check surplus before refitting.')
        add('shields_2 shields_3 shields_4',80,92,'针对能量主炮加盾，保留装甲应对其他火力。','Shield against energy weapons and keep armor for other damage.')
        add('arc_emitter_1',88,99,'长射程穿透。先确认有可用的轴基槽。','Long-range penetration. Verify an available X slot.')
        add('lasers_2 disruptors_1 disruptors_2 disruptors_3',74,80,'开短程穿透线，交战前确认能贴近。','Open the close bypass line. Test whether ships reach firing range.')
        add('volatile_motes',40,31,'先开微粒供应，再查合金科技权重。','Check mote access for alloy research.',
            check('cqa','<=',0)+' NOT = { '+cq14_motes+' }')
        add('physics_1',77,18,'用准备期提高物理产出。','Improve physics output during preparation.')
        add('sensors_2 hyper_drive_2',42,58,'比较追踪和援军赶到前线的时间。','Review tracking and time for reinforcements to arrive.')
    elif area=='engineering':
        add('mining_1',40,24,'先补矿物，核对实际冶金投入。','Stabilize mineral inputs for actual production.',check('cqendm','<',0))
        add('alloys_1',91,61,'扩充冶金前核对原料、岗位与微粒。','Check inputs, jobs and motes before expanding forges.',
            check('cqa','<=',0),cq14_motes)
        add('destroyers cruisers',97,91,'护卫舰之后走驱逐、巡洋。先核对能否配齐武器。','Follow corvettes with destroyers and cruisers. Verify weapon availability.',extra=std)
        add('swarmer_missiles_1',93,98,'远射候选。先观察拦截和装甲层伤害。','Test ranged missiles against interception and armor.',extra=p10or(std,bio))
        add('missiles_2',87,81,'为常规舰体打开蜂群导弹路线。','Open the swarmer path for conventional hulls.',extra=std)
        add('cruiser_build_speed',81,95,'常规巡洋舰建速加 25%，造价减 5%。先查船坞是否有空位。','Cruiser speed +25%, cost −5%. Check available shipyards.',extra=std)
        add('rare_crystals',42,38,'近战巡洋样舰需要水晶。先核对可替代的远程配装。','The close cruiser example needs crystals. Check a ranged alternative.',
            'has_technology = tech_disruptors_2 NOT = { has_technology = tech_swarmer_missiles_1 } '+check('cqnowc','<',3.75),std)
        add('arkship_construction',74,64,'游牧路线核对方舟与移动补给。','Check arkships and mobile logistics for nomads.')
        add('starbase_3',74,68,'扩建前线星港，单独核对实际新增船坞。','Upgrade forward starbases. Count actual shipyard additions.')
        add('afterburners_1 thrusters_2 ship_armor_2',54,72,'补机动与生存，再看战报中的接敌损失。','Improve mobility or armor. Inspect approach losses.')
        add('battleships',56,67,'打开轴基武器路线。别等整条战列线才接战。','Open the X weapon line without delaying contact for it.',extra=std)
        add('swarmer_missiles_2',52,73,'先比较弹幕被拦截的比例与换装成本。','Check interception and refit cost before upgrading missiles.',extra=p10or(std,bio))
        add('engineering_1',76,17,'准备期提升工程产出。','Increase engineering output during preparation.')
    else:
        add('eco_simulation food_processing_1',46,32,'补粮，检查生物舰与催化冶金的共同消耗。','Cover food needs of pops, bioships and catalytic production.',
            p10or(check('cqendf','<',0),p10gt('cqbio')+' '+check('cqf','<=',0)))
        add('doctrine_navy_size_1 doctrine_navy_size_2 doctrine_navy_size_3',68,75,'扩舰容以减轻超限维护，另查单支舰队指挥上限。','Reduce over-cap upkeep. Check fleet command limit separately.',
            p10gt('cqcap')+' '+check('cqroom','<=',0))
        add('harbingers',98,94,'从织蛛转孵后，按成长阶段检查机库与武器槽。','From weavers to harbingers. Check hangars and weapons by stage.',extra=bio)
        add('strike_craft_1 strike_craft_2 strike_craft_3',88,87,'生物舰的舰载机走社会学。查看实际出击与拦截。','Bioship strike craft use society. Verify sorties and interception.',extra=bio)
        add('harbinger_build_speed harbinger_growth_1',74,89,'比较新造与成长所需时间，确认有粮。','Compare fresh construction and growth time. Check food.',extra=bio)
        add('stingers',65,62,'为后续轴基武器留路线，先核对现役舰体。','Keep the X weapon line open after verifying active hulls.',extra=bio)
        add('society_1',78,24,'准备期提高社会学产出。','Increase society output during preparation.')
    return out

def crisis14_route(area):
    assert area in cq14_areas
    w=crisis14_calc()+[mathv('cq'+v,0) for v in ('best','score','count','months','cost')]
    w.append(mathv('cqrate','value:sst_flow_'+area+'_research'))
    for n,(key,gate,prep,fight,cn,en,urgent) in enumerate(cq14_topics(area),1):
        parts=[inc('cqcount',1),Cond(p10gt('cqwar'),mathv('cqrank',fight),mathv('cqrank',prep))]
        if urgent:parts.append(Cond(urgent,inc('cqrank',100)))
        parts.append(Cond(check('cqrank','>','sst_cqscore'),block([
            mathv('cqbest',n),mathv('cqscore','sst_cqrank'),mathv('cqcost',int(tech12_rows[dt12_index[key]]['cost']))])))
        w.append(Cond(gate,block(parts)))
    # Use only base points and current income, separate from empire size, speed and card timing.
    w.append(Cond(p10gt('cqbest')+' '+p10gt('cqrate'),block([mathv('cqmonths','sst_cqcost',('/','sst_cqrate')),ceil('cqmonths')])))
    return w

def crisis14_init(home_id=701,home_key='sst_joint_home'):
    titles=[('25 倍肃正 · 首战到终局','25x Contingency'),('物理 · 护盾和火控','Physics and fire control'),
        ('工程 · 船体和火力','Engineering and weapons'),('社会 · 舰容和生物舰','Society and bioships'),
        ('现有科技能试哪种配装？','Check possible loadouts'),('首战与通关判据','Contact and victory checks')]
    links=[nav(1101+i,*t) for i,t in enumerate(titles)]
    homebtn=B(home_id,home_key)
    def page(i,d,w,opts):
        cpage(1101+i,*titles[i],d,w,opts+[homebtn,close])
    choices=[
        ('已见肃正战败标志。另查其他危机和胜利条件。','Contingency defeat flag seen. Check other crises and victory rules.'),
        ('先保供电，检查舰队维护、发电岗位与贸易。','Protect energy. Review upkeep, technician jobs and trade.'),
        ('先保粮食，查人口、催化冶金及生物舰消耗。','Secure food. Check pops, catalytic industry and bioships.'),
        ('先补矿物，再安排追加冶金和施工。','Secure minerals before more forges and construction.'),
        ('暂停追加用钢，核对补舰与工程是否重复占款。','Hold extra alloy spending. Check for overlapping orders.'),
        ('舰容已满或超限。查锚地与舰容学说，核算超限维护。','Capacity full or exceeded. Check anchorages, doctrines and upkeep.'),
        ('合金月净非正。先核对原料和冶金岗位。','No alloy surplus. Check inputs and metallurgist jobs.'),
        ('生物舰缺持续余粮。先核对成长和补舰开支。','No sustained food surplus. Check growth and bioship costs.'),
        ('常规线先核对驱逐、巡洋进度。首战用现役舰。','Check destroyer and cruiser progress. Use active ships for contact.'),
        ('生物线先核对织蛛、孵后和粮食。首战按当前阶段配装。','Check weavers, harbingers and food. Fit the current growth stage.'),
        ('核对是否有孤立游击队，先留退路再接敌。','Look for an isolated patrol and a retreat route before contact.'),
        ('准备期先选可量产舰型，保留补舰预算和前线船坞。','Pick a repeatable design. Reserve materials and forward yards.')]
    cn='\\n\\n月净　合金 [Root.sst_cqa]　能量 [Root.sst_cqe]　食物 [Root.sst_cqf]\\n六个月后　合金 [Root.sst_cqenda]　能量 [Root.sst_cqende]　食物 [Root.sst_cqendf]　矿物 [Root.sst_cqendm]\\n舰容 [Root.sst_cqused] / [Root.sst_cqcap]，上限为零时请手查。\\n按本月净流量外推，未扣新订单和未来战损。25 倍为目标情景，实际倍率请核对开局设置。'
    en='\\n\\nMonthly alloys [Root.sst_cqa], energy [Root.sst_cqe], food [Root.sst_cqf].\\nSix-month balances A [Root.sst_cqenda], E [Root.sst_cqende], F [Root.sst_cqendf], minerals [Root.sst_cqendm].\\nNaval use [Root.sst_cqused] / [Root.sst_cqcap]. Check zero caps manually. Fixed flows exclude new orders and losses. Confirm the 25x scenario in settings.'
    page(0,[(p10eq('cqfocus',i),z+cn,e+en) for i,(z,e) in enumerate(choices,1)],crisis14_calc(),[B(1301,'sst_nav_1301')]+links[1:])
    for j,area in enumerate(cq14_areas,1):
        d=[(p10eq('cqbest',0),'当前清单无可研新项。核对在研项目、前置、层级和特殊条件。可回科研路线查看其他目标。',
              'No new eligible item on this shortlist. Check active research, prerequisites, tiers and special conditions.')]
        for n,(key,gate,prep,fight,z,e,urgent) in enumerate(cq14_topics(area),1):
            label='§Y$'+key+'$§!\\n'
            d.append((p10eq('cqbest',n),label+z+'\\n\\n通过可研筛选 [Root.sst_cqcount] 项，未读手牌。先看断供和舰容，再按备战或交战顺序选。仅在抽到时考虑。\\n基础费用 [Root.sst_cqcost]，按当前月产折合 [Root.sst_cqmonths] 个月，零为未知。未计规模、进度和速度修正。',
                label+e+'\\n\\nEligible shortlist [Root.sst_cqcount]. Supply and capacity first, then preparation or combat priorities. Consider only if drawn. Hand unknown.\\nBase cost [Root.sst_cqcost] equals [Root.sst_cqmonths] months of current output. Zero unknown. Excludes size, progress and speed.'))
        page(j,d,crisis14_route(area),[links[0],links[4],B(721,'sst_nav_721'),B(821,'sst_nav_821')])
    fits=[
        ('特殊舰体。请按实际槽位试装，先比有效射程与战损。','Special hulls. Check slots, effective range and losses manually.'),
        ('孵后可试机库加蜂群导弹。按成长阶段看槽位，别套用常规导弹穿盾率。','Try harbingers with hangars and swarmers. Check stage slots and biological penetration.'),
        ('已有孵后。查社会学的舰载机和工程的蜂群导弹。','Harbingers available. Check society strike craft and engineering swarmers.'),
        ('按现役生物舰阶段安排屏护，保留补员粮食。','Use current bioship stages to screen. Reserve food for replacements.'),
        ('可试轴基电弧。保持距离，核对命中、硬化、供电和补充周期。','Try X arc weapons. Check range, accuracy, hardening, power and replacement time.'),
        ('常规巡洋可试六中槽蜂群 I，基础射程 120。看拦截与装甲伤害。','Try six M swarmer I slots on conventional cruisers. Base range 120. Check interception and armor damage.'),
        ('常规巡洋可试六中槽裂解 II，基础射程 40。先看贴近前损失。','Try six M disruptor II slots. Base range 40. Check losses before closing.'),
        ('先试低阶裂解，核对水晶与近身损失，别默认完全穿透。','Test early disruptors. Check crystals and approach losses. Penetration is partial.'),
        ('巡洋已有，先补蜂群或裂解线。检查反应堆、电脑和推进。','Cruisers available. Check swarmers or disruptors, reactor, computer and propulsion.'),
        ('先用能量产的护卫舰分担火力，查驱逐到巡洋的进度。','Use replaceable corvettes to screen. Check the route to cruisers.')]
    d=[]
    for i,(z,e) in enumerate(fits):
        if 5<=i<=8:
            z+='\\n参考六中槽样舰单艘 1509 合金，裂解 II 另需 3.75 水晶。按库存仅计材料，蜂群 I 上限 [Root.sst_cqprice] 艘，裂解 II 上限 [Root.sst_cqclose] 艘。'
            e+='\\nSample cost 1509 alloys each, plus 3.75 crystals for disruptor II. Stock-only bounds, swarmer I [Root.sst_cqprice], disruptor II [Root.sst_cqclose].'
        d.append((p10eq('cqfit',i),z+'\\n仅筛核心科技，非完整图纸。另核对实际功率、价格、船坞和已占预算。幽灵信号期间检查智能电脑减益。',
            e+'\\nCore tech only. Verify slots, power, prices, shipyards and reserved resources. Check sapient computer penalties during the Ghost Signal.'))
    previews=[B(preview[k],'sst_view_'+k,when=unlock(k)) for k in ('phase','kite','b0','biop')]
    page(4,d,crisis14_calc(),[links[0],links[5]]+previews+[fleetback])
    stages=[
        ('尚未检测到入侵。2250 年初首战是推演目标，先定撤离点和补员港。','No invasion detected. Plan a retreat and a replacement port for the 2250 test.'),
        ('常规战时。尚未检测到肃正入侵，别把其他战争的战损当作肃正样本。','Regular war. Keep losses against other foes separate.'),
        ('已见幽灵信号。检查智能电脑减益，核实敌舰是否已出现。','Ghost Signal seen. Check sapient computers and confirm enemy arrival.'),
        ('入侵中。分开观察游击队 5+10 和守军 16+35，实际可能叠队。','Invasion. Separate roaming 5+10 from guard 16+35. Fleets can stack.'),
        ('已有机械星球被摧毁。查剩余枢纽与最终巢穴，别把一场胜利当作通关。','A machine world has fallen. Check remaining hubs and the final lair.'),
        ('已见原版肃正战败标志。实际倍率、首战年份和己方贡献仍需单独核实。','Vanilla defeat flag seen. Verify crisis strength, first contact date and your contribution separately.')]
    cn='\\n\\n记录首战日期、敌方编成、进入射程前损失和敌我击毁数。比较下一波到达与补舰返场日期。补不齐就撤回缩短航线。\\n四个枢纽后还要处理最终巢穴。按任务日志与战败事件核实。本页无法读取战报或估算胜率。'
    en='\\n\\nLog date, enemy mix, losses before firing and kills on both sides. Compare next wave and replacement arrival. Fall back if late.\\nAfter four hubs verify the final lair, situation log and defeat event. No battle log access or win probability.'
    page(5,[(p10eq('cqphase',i),z+cn,e+en) for i,(z,e) in enumerate(stages)],crisis14_calc(),
         [links[0],links[4],B(811,'sst_nav_811'),B(704,'sst_nav_704')])
