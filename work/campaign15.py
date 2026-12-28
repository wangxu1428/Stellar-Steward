"""Strategic advice only. Recompute on demand, with no persistent choices here."""

# Group similar constraints, not identical optimal routes. Do not assume the
# original event chain remains open, or a player still has their original home.
cg15_origins = (
    ('default golden_generation','先补可立即上岗的基础岗位。第二个生产中心能自给后，再把首都岗位转向本局目标。','Fill essential vacancies. Shift capital jobs to your goal once a second production base can sustain itself.'),
    ('lost_colony great_mosaic syncretic_evolution','先核对各物种能承担的岗位和宜居性。发现同族或潜在盟友后，重算移民与防务成本。','Check job access and habitability by species. Revisit migration and defense when contact opens new options.'),
    ('doomsday','母星仍受威胁时，先确认撤离目的地、住房和运输费用。安全转移后，再重建生产链。','While the homeworld is at risk, secure a destination, housing and evacuation funds. Rebuild after the move.'),
    ('synthetic_fertility','若人口危机仍在，先保转化项目的科研与维护预算。完成后按新人口的真实维护重算。','While population loss continues, protect the conversion project and its upkeep. Reprice the economy after conversion.'),
    ('void_dwellers void_machines shattered_ring','比较修复现有空间与新建居住地的成本。先填得满新岗位，再用剩余合金扩建。','Compare repairs with new living space. Check workers first and commit only spare alloys.'),
    ('default_nomads sacred_path heirs_of_the_khan forever_cruise','先核对舰队维护与可用停靠点。比较移动和停留的收入差，不直接套用普通殖民回本期。','Check fleet upkeep and safe stops. Compare moving with staying before using a colony payback estimate.'),
    ('progenitor_hive tree_of_life wilderness','扩张前核对本起源维持新据点的特殊条件。保住本地支持设施和基本产出，再批量开发。','Check the special support each new site requires. Secure local support and output before scaling.'),
    ('arc_welders remnants starlit_citadel','修复或扩建前，先留出必要维护和替补舰成本。若项目回收慢于威胁到达，分段投入。','Price upkeep and replacements before restoration. Stage construction if threats arrive before payback.'),
    ('imperial_vassal scion common_ground hegemon','先核对条约中的上缴和防务义务。以扣除上缴后的净产出规划，不能把援军当成自有舰队。','Read transfers and defense clauses first. Budget after tribute and separate allied from owned fleets.'),
    ('payback broken_shackles fear_of_the_dark unplugged','先补起源事件留下的科技、稳定度或防御缺口。能独立维持补给后，再承担下一场战争。','Repair any science, stability or defense gaps left by events. Secure supply before accepting another war.'),
    ('necrophage clone_army evolutionary_predators overtuned','先按本局人口来源核对可持续补员和岗位资格。若人口跟不上，先提高现有岗位效率。','Audit sustainable population growth and job eligibility. Improve existing jobs when staffing falls behind.'),
    ('machine mechanists lost_makers cybernetic_creed shroud_forged','新建组装或改造设施前，先核对实际投入与能源。供给稳定后再加科研，转化后重算维护。','Check inputs and energy before expanding assembly or conversion. Add research on stable supply and recheck upkeep after conversion.'),
    ('ocean_paradise ocean_machines life_seeded subterranean subterranean_machines post_apocalyptic post_apocalyptic_machines lithoid','先比较候选星球实际宜居性与资源维护。差距大时先深化母星开发，保留迁移或环境改造方案。','Compare habitability and actual upkeep. If sites lag far behind home, invest locally and review migration or terraforming.'),
    ('shroudwalker_apprentice mindwardens toxic_knights endbringers','核对起源任务和飞升资格，将必须支付的稀缺资源先留出。若错过当前窗口，保留通用科研备选。','Reserve scarce inputs for available projects and ascension. Keep a general research alternative if a window closes.'),
    ('legendary_leader legendary_leader_death legendary_leader_imperial legendary_leader_dictatorial','先核对现任领袖与议程增益。用失去关键加成后的收支测试扩张计划。','Check the current ruler and agenda. Stress-test expansion without their most important bonus.'),
    ('treasure_hunters riftworld shoulders_of_giants here_be_dragons galactic_doorstep primal_calling star_slingshot','先保证探索队和本土防御有预算。遗珍、远征和事件回报等到手后再计入下一轮。','Fund exploration and home defense. Count rewards only once received.'),
    ('storm_chasers red_giant cosmic_dawn','核对当前环境和事件时限。高风险区域先保撤离和替代收入，风险解除后再恢复长工期投资。','Check local hazards and deadlines. Secure fallback income and evacuation before long projects.'),
    ('fruitful','核对新据点的实际增长、岗位和维护。优先补给无法自给的据点，再启动下一轮扩张。','Check growth, jobs and upkeep on new sites. Stabilize dependent colonies before the next expansion.')
)

def campaign15_init():
    title=[('本局路线 · 现在做什么','Campaign · Next move'),
           ('四阶段路线与转型','Four stages and transitions'),
           ('按文明调整分工','Economy by empire'),
           ('按起源调整顺序','Origin priorities'),
           ('何时转入战备','When to mobilize')]
    home,road,civ,origin,mobilize=[nav(i,*t) for i,t in enumerate(title,1601)]
    def goto(n,z,e):
        return B(n,L('sst_cg_to_'+str(n),z,e))
    menu=B(701,'sst_joint_home')
    cards=goto(1401,'查看本次科研选牌','Current research offers')
    switches=goto(1501,'托管项目与授权','Automation settings')
    goal=goto(602,'调整目标和期限','Goal and horizon')
    strategy=goto(501,'文明与发展','Empire details')
    origins=goto(502,'生效理念与修正','Active civics and modifiers')
    supply=goto(1001,'核对两年预算','Check 24-month budget')
    readiness=goto(1301,'补舰能否赶上','Reinforcement timing')
    virtual=goto(505,'虚拟扩张临界点','Virtual colony margin')
    crisis=goto(1101,'肃正应对','Contingency response')
    eco=goto(301,'战争经济','War economy')
    ship=goto(201,'舰船方案','Ship options')
    prefs=[mathv('cgmode',0),Cond('is_variable_set = ssw_plan_mode',mathv('cgmode','ssw_plan_mode')),
           Cond('NOR = { '+' '.join(p10eq('cgmode',j) for j in range(4))+' }',mathv('cgmode',0))]
    phases=[mathv('cgage',0)]+[Cond('years_passed >= '+str(year),mathv('cgage',n))
                               for n,year in enumerate((20,50,100),1)]
    labels=[('开局','Opening'),('发展','Growth'),('转型','Transition'),('后期','Late game')]
    warning='NOT = { has_global_flag = ai_invasion_defeated } OR = { has_global_flag = ai_invasion_ongoing has_global_flag = ai_ghost_signal }'
    # Earliest projected exhaustion. No pooling, trades, future builds or
    # recoveries. On ties prefer the ordering here. Ignore idle zero stocks.
    cash=[('trade','贸易额','Trade'),('energy','能量币','Energy'),('food','食物','Food'),
          ('minerals','矿物','Minerals'),('consumer_goods','消费品','Consumer goods'),('alloys','合金','Alloys')]
    work=prefs+phases+[mathv('cgdays',7),mathv('cggap',0),mathv('cgnet',0),mathv('cgstock',0),
                       mathv('cgdoom',0),mathv('cgstep',0)]
    for n,(key,_,_) in enumerate(cash,1):
        pick=block([mathv('cgdays','sst_cgspan'),mathv('cggap',n),mathv('cgnet','sst_cgflow'),mathv('cgstock','sst_cgbank')])
        work+=[mathv('cgflow','value:sst_flow_'+key),mathv('cgbank','value:sst_stock_'+key),
               mathv('cgclose','sst_cgflow',('*',6),('+','sst_cgbank')),
               Cond(check('cgflow','<',0)+' '+check('cgclose','<=',0),block([
                   mathv('cgspan','sst_cgbank',('*',-1),('/','sst_cgflow')),low('cgspan'),
                   Cond(check('cgspan','<=',6)+' '+check('cgspan','<','sst_cgdays'),pick)]))]
    work+=[Cond('has_origin = origin_doomsday','every_owned_planet = { limit = { is_doomsday_planet = yes } root = { '+mathv('cgdoom',1)+' } }'),
           rd('cgdays',1),rd('cgstock',1),rd('cgnet',2)]
    steps=[]
    def step(test,to,zh,en):
        steps.append((test,to,zh,en))
    step(p10gt('cgdoom'),1604,'末日母星仍在。先安排安全据点和撤离，检查是否还有时间建造。','Doomed world still present. Secure a destination and evacuation before long builds.')
    for n,(_,zh,en) in enumerate(cash,1):
        step(p10eq('cggap',n),1001,zh+'最先告急。库存 [Root.sst_cgstock]，月净 [Root.sst_cgnet]，约 [Root.sst_cgdays] 个月用尽。先补缺口，暂缓新增维护。',
             en+' runs out first. Stock [Root.sst_cgstock], net [Root.sst_cgnet]/mo, about [Root.sst_cgdays] mo left. Cover the gap before adding upkeep.')
    step('any_situation = { OR = { is_situation_type = situation_planetary_revolt is_situation_type = situation_ideological_revolt } }',1201,
         '已有叛乱局势。先看涉及星球的进度与稳定度，避免抽走维稳人口。','A revolt is active. Check progress and stability before moving workers.')
    step(warning,1101,'已检测到肃正相关信号。先核对舰船电脑、对手防御和增援到场时间。','Contingency signal. Check computers, enemy defenses and reinforcement time.')
    step('is_at_war = yes',301,'战时先核对最近战损和补给。补舰到不了前线时，优先缩短航程或收缩防线。','At war. Check losses and supply. Shorten the route or defend closer to home if replacements arrive late.')
    step('has_origin = origin_synthetic_fertility years_passed < 20',1604,'先核对合成繁育项目是否仍有时间压力。未完成时优先保障项目。','Review the Synthetic Fertility deadline. Fund unresolved projects first.')
    step(p10eq('cgmode',2),1605,'战备目标。先找出舰容、舰型、支付能力或到场时间的瓶颈，再扩产。','Military goal. Check capacity, hulls, payment and timing before increasing production.')
    step(p10eq('cgmode',1),1401,'科研目标。先比较三系实际候选，再核对前置与岗位维护。','Research goal. Rank the actual offers, then check prerequisites and upkeep.')
    step(p10eq('cgmode',3),504,'传统与飞升目标。先核对采纳条件，比较凝聚力预算与规模成本。','Tradition goal. Check adoption, unity and empire size costs.')
    step('has_tradition = tr_virtuality_1',505,'虚拟簇集已生效。先算下一颗殖民地对旧星球的影响。','Clustered Capacity active. Check the impact of a new colony on existing output.')
    for i,(target,z,e) in enumerate(((1604,'先核对起源的期限和人口来源，再选首个专业化方向。','Check deadlines and population sources before specializing.'),
               (1001,'比较补岗、迁移和施工。先解决最早的预算缺口，再确定扩张顺序。','Compare staffing, migration and construction before expanding.'),
               (515,'比较冶金与科研的机会成本。补员有余时再投入新一轮研究。','Compare forges and research. Add science once replacements are covered.'),
               (1605,'核对舰队补给和危机准备。若没有近期威胁，继续比较技术与规模收益。','Review supply and readiness. Without nearby threats, compare technology and size returns.'))):
        step(p10eq('cgage',i),target,z,e)
    descriptions=[];buttons=[]
    for n,(gate,dest,z,e) in enumerate(steps,1):
        work.append(Cond(p10eq('cgstep',0)+' '+gate,mathv('cgstep',n)))
        when=p10eq('cgstep',n)
        descriptions.append((when,'§Y当前优先§!\\n'+z+'\\n\\n六项资源按当前月净估算半年，不含新支出、战损和未成交订单。重开时刷新。',
            '§YFirst priority§!\\n'+e+'\\n\\nSix resources at current net over six months. Excludes new costs, losses and pending trades. Reopen to update.'))
        buttons.append(B(dest,L('sst_cg_open_'+str(n),'查看首选依据','Inspect first priority'),when=when))
    cpage(1601,*title[0],descriptions,work,buttons+[road,civ,origin,mobilize,cards,goal,switches,menu,close])

    routes=[
      ('均衡','Balanced',[
        ('先补就业、住房和基础收支。','Secure jobs, housing and income.'),
        ('优先开发能填满岗位的据点。','Develop sites with available workers.'),
        ('比较新殖民地与现有星球升级。','Compare new colonies with upgrades.'),
        ('留足补舰能力，再投长期项目。','Fund replacements before long projects.')]),
      ('科研','Research',[
        ('保住研究维护，优先取提速科技。','Fund upkeep and check research speed cards.'),
        ('补足最慢学科，检查后继科技。','Lift the slowest field and check successors.'),
        ('按目标科技的前置调整研究顺序。','Work back from your target technology.'),
        ('按实战缺口比较循环研究和扩产。','Compare repeatables with production gaps.')]),
      ('战备','Military',[
        ('先稳收入，核对船坞与舰型。','Secure income and inspect yards and hulls.'),
        ('按预期战损反推补给产能。','Size production for expected losses.'),
        ('按交战日期倒排建造和航程。','Schedule launches against contact time.'),
        ('按实损调整配装和增援批次。','Adjust designs and batches to losses.')]),
      ('传统与飞升','Traditions',[
        ('核对起源限制和首套传统成本。','Check origin limits and first tradition cost.'),
        ('预留凝聚力，补齐可选路线前置。','Reserve unity and cover prerequisites.'),
        ('对比升星、传统和法令的机会成本。','Compare planetary tiers, traditions and edicts.'),
        ('复核规模边际，再增设殖民地。','Check marginal size cost before expansion.')])]
    roadrows=[]
    for j,(name,en,items) in enumerate(routes):
        for i in range(4):
            def timeline(lang):
                return '\\n'.join(('§G▶ ' if i==k else '')+labels[k][lang]+'　'+x[lang]+('§!' if i==k else '') for k,x in enumerate(items))
            roadrows.append((p10eq('cgmode',j)+' '+p10eq('cgage',i),
              '§Y'+name+'§!　从开局第 20、50、100 年分段\\n'+timeline(0)+'\\n\\n时间仅作参考。断供、叛乱、开战时先处理当前优先项，恢复后再回到原目标。',
              '§Y'+en+'§!   Milestones at years 20, 50 and 100\\n'+timeline(1)+'\\n\\nIllustrative timing. Address shortages, revolt or war first. Resume your goal after recovery.'))
    cpage(1602,*title[1],roadrows,prefs+phases,[home,cards,supply,goal,switches,close])

    profiles=[
       ('has_tradition = tr_virtuality_1','虚拟簇集','Virtual clusters','扩张前先算已有殖民地的损益，优先填充已开发区域。','Check losses across current colonies before expansion. Fill existing sites first.'),
       ('is_wilderness_empire = yes','荒野','Wilderness','先核实生物质与地块转换条件，不按普通岗位迁移安排。','Check biomass and conversion constraints before applying staffing estimates.'),
       ('is_nomadic = yes','游牧','Nomadic','先确认移动与停靠后的供给，再安排舰队生产。','Verify supplies on the move and while docked before ordering production.'),
       ('is_hive_empire = yes','蜂巢','Hive','先保繁殖和研究所需投入。扩建前检查维护岗位与舒适度。','Protect growth and research inputs. Check maintenance jobs and amenities.'),
       ('is_megacorp = yes','企业','Corporate','先看贸易额与分部净回报。把外交准入和开办成本一起算。','Check trade and branch returns against access and setup costs.'),
       ('OR = { is_machine_empire = yes is_individual_machine = yes }','机械','Machine','先保能源与组装投入，再比较虚拟、模块化和纳米路线。','Fund energy and assembly before comparing machine paths.'),
       ('is_gestalt = yes','格式塔','Gestalt','检查维护岗位、舒适度和实际研究投入，跳过本国不用的资源链。','Check maintenance jobs, amenities and actual research inputs. Skip unused resources.'),
       ('always = yes','通用经营','General economy','先看宜居性与专家投入。若工人不足，先补现有岗位再扩建。','Check habitability and specialist inputs. Fill vacancies before building.')]
    prof=match_group([(t,'§Y'+z+'§!\\n'+a+'\\n\\n殖民地 [Root.sst_cgworlds]　月净凝聚力 [Root.sst_cgunity]　月净贸易额 [Root.sst_cgtrade]\\n这里只展示优先匹配的一项。另查起源和舰型。',
                     '§Y'+e+'§!\\n'+b+'\\n\\nColonies [Root.sst_cgworlds]   Unity [Root.sst_cgunity]/mo   Trade [Root.sst_cgtrade]/mo\\nFirst matching constraint. Check origin and hulls separately.') for t,z,e,a,b in profiles])
    cpage(1603,*title[2],prof,[mathv('cgworlds','trigger:num_owned_planets'),
        mathv('cgunity','value:sst_flow_unity'),rd('cgunity',1),mathv('cgtrade','value:sst_flow_trade'),rd('cgtrade',1)],
        [origin,strategy,virtual,mobilize,home,close])
    info=[];assigned=set()
    for names,zh,en in cg15_origins:
        for name in names.split():
            key='origin_'+name
            assert key in origins09 and key not in assigned,key
            assigned.add(key)
            info.append(('has_origin = '+key,'§Y'+tag(key)+'§!\\n'+zh+'\\n\\n按相近约束分组。事件进度、权限与实际花费还需查看本局。',
                        '§Y'+tag(key)+'§!\\n'+en+'\\n\\nGrouped by constraints. Confirm active events, permissions and costs.'))
    info.append(('NOR = { '+' '.join('has_origin = '+key for key in sorted(assigned))+' }',
        '本起源未分组。先检查实际修正、事件期限与生存资源，不套用其他起源的开局顺序。',
        'Unclassified origin. Check active modifiers, deadlines and supplies before adopting a route.'))
    cpage(1604,*title[3],info,[],[origins,civ,road,home,close])

    prep=[mathv('cgused','trigger:used_naval_capacity_integer'),mathv('cgcap','trigger:max_naval_capacity'),
          mathv('cga','value:sst_flow_alloys'),mathv('cgf','value:sst_flow_food')]
    tiers=[(warning,'肃正信号已出现。检查电脑与穿透配置，分离无力及时赶到的增援。','Contingency signal. Review computers, bypass and late arrivals.'),
        ('is_at_war = yes','已开战。先用实际战损核对能否补齐。若入不敷出，缩短战线。','At war. Compare losses with replacements. Shorten the front if funding fails.'),
        (p10gt('cgcap')+' '+check('cgused','>=','sst_cgcap'),'已达舰容。比较扩容和超限维护后再铺舰。','At naval capacity. Compare expansion and excess upkeep before ordering.'),
        (check('cga','<=',0),'合金净产未转正。先查库存和产线，再决定能否承担连续补舰。','Alloy net is not positive. Check reserves and production before sustained replacements.'),
        ('country_uses_bio_ships = yes '+check('cgf','<=',0),'生物舰食物净产未转正。先核对舰体投入和库存。','Food net is not positive. Check biological hull inputs and stocks.'),
        ('always = yes','先用预计接战日期倒排船坞与航程。若来不及，先调整集结位置。','Work back from contact time. Change the assembly point if arrivals would be late.')]
    ready=[]
    for t,zh,en in match_group(tiers):
        for yes,z,e in [('yes','生物舰，另核对成长阶段。','Biological ships. Check growth stages.'),
                        ('no','按本国可用舰型核对。','Check your available hulls.')]:
            ready.append((t+' country_uses_bio_ships = '+yes,
                zh+'\\n'+z+'\\n\\n舰容 [Root.sst_cgused] / [Root.sst_cgcap]　月净合金 [Root.sst_cga]　月净食物 [Root.sst_cgf]\\n此页不估计胜率。',
                en+'\\n'+e+'\\n\\nNaval use [Root.sst_cgused] / [Root.sst_cgcap]   Net alloys [Root.sst_cga]   Food [Root.sst_cgf]\\nNo victory probability inferred.'))
    cpage(1605,*title[4],ready,prep,[readiness,eco,ship,crisis,home,close])
