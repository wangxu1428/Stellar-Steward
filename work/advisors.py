"""Bounded comparisons. Never enact an edict, assignment, colonization or research choice."""
def leaders(local=False):
    steps=[]
    for role,code in [('official','off'),('scientist','sci')]:
        steps.extend([mathv(code,0),mathv('count'+code,0)])
        update=block([inc('count'+code,1),mathv('candidate','prev.trigger:has_total_skill'),
                    Cond(check('candidate','>','sst_'+code),mathv(code,'sst_candidate'))])
        scan='every_owned_leader = { limit = { leader_class = '+role+' is_idle = yes is_councilor = no is_ruler = no } root = { '+update+' } }'
        steps.append('owner = { '+scan+' }' if local else scan)
        steps+=[mathv('direct'+code,'sst_'+code,('*',2))]
    return steps
cpage(506,'官员 · 谁能接手？','Available governors',(
   '空闲非内阁、非统治者人选\\n官员 [Root.sst_countoff] 人，最高 [Root.sst_off] 级。直属星球八类岗位资源修正 +[Root.sst_directoff]%，人口规模修正 −[Root.sst_directoff]%。\\n科学家 [Root.sst_countsci] 人，最高 [Root.sst_sci] 级。研究岗位额外劳动力 +[Root.sst_directsci]%。\\n星区效果减半，只覆盖没有直属总督的合格殖民地。特质、内阁、背景星和派驻限制另算。\\n打开星球参谋比较该星现任和空闲人选。',
   'Idle, non-council, non-ruler candidates.\\nOfficials [Root.sst_countoff], best level [Root.sst_off], eight resource outputs +[Root.sst_directoff]%, local pop size −[Root.sst_directoff]%.\\nScientists [Root.sst_countsci], best [Root.sst_sci], researcher workforce +[Root.sst_directsci]%.\\nSector effects are halved, only on eligible colonies without local governors. Traits and assignment rules excluded. Compare on each colony.'),leaders(),[science,solver,strategy,close])
localgov=leaders(True)+[mathv('incumbent',0),mathv('oldres',0),mathv('oldlab',0),mathv('other',0),
    Cond('exists = leader',block([mathv('incumbent','leader.trigger:has_total_skill'),
        Cond('leader = { leader_class = official }',mathv('oldres','sst_incumbent',('*',2)),
             Cond('leader = { leader_class = scientist }',mathv('oldlab','sst_incumbent',('*',2)),mathv('other',1)))])),
    mathv('oldsize','sst_incumbent',('*',2))]
for code in ['off','sci']:
    localgov.extend([mathv('economy'+code,'sst_directoff' if code=='off' else 0,('-','sst_oldres')),
                     mathv('research'+code,'sst_directsci' if code=='sci' else 0,('-','sst_oldlab')),
                     mathv('popsize'+code,'sst_oldsize',('-','sst_direct'+code))])
govdesc=[]
for cond,label,en in [('exists = leader '+check('other','=',1),'现任还有其他职业效果，表中只比列出的修正。','Other effects on incumbent excluded.'),
                       ('exists = leader','现任直属总督 [Root.sst_incumbent] 级。','Local governor level [Root.sst_incumbent].'),
                       ('always = yes','未检出直属总督。按空缺比较，未扣星区加成。','No local governor. Sector contribution excluded.')]:
    for off,sci in [(0,0),(0,1),(1,0),(1,1)]:
        row=cond+' '+check('off','>' if off else '=',0)+' '+check('sci','>' if sci else '=',0)
        cn=label+'\\n换人后修正差值，单位为百分点\\n资源岗位产出／研究岗位额外劳动力／本星人口规模\\n'
        ee=en+'\\nChange in percentage points\\nResources / researcher workforce / local pop size\\n'
        for flag,k,z,e in [(off,'off','官员','Official'),(sci,'sci','科学家','Scientist')]:
            if flag:
                stats09=' [Root.sst_'+k+']   '+' / '.join('[Root.sst_'+a+k+']' for a in ('economy','research','popsize'))+'\\n'
                cn+=z+stats09;ee+=e+stats09
        if not off and not sci:cn+='没有空闲的非内阁候选。\\n';ee+='No idle candidates.\\n'
        govdesc.append((row,cn+'只按等级比较，不撤换现任。人口规模一列越低越好。',ee+'Skill only. Lower pop size is better. No assignments.'))
render(16,'总督 · 换人的代价','Governor trade-offs',match_group(govdesc),localgov,[back,close])
# Staffed base jobs. Each data point represents 100 workforce in the 4.6 economic model.
jobgroups=[['technician','technician_drone'],['farmer','agri_drone'],['miner','mining_drone'],['foundry','fabricator'],
           ['physicist','biologist','engineer','calculator_physicist','calculator_biologist','calculator_engineer'],
           ['ark_harvester','ark_harvester_gestalt']]
staffvals=[]
for i,group09 in enumerate(jobgroups):
    staffvals.append('sst_staff'+str(i)+' = { base = 0 '+' '.join('complex_trigger_modifier = { trigger = num_assigned_jobs parameters = { job = '+job+' } mode = add }' for job in group09)+' }')
emit('common/script_values/sst_staff.txt','\n'.join(staffvals))
def staffing():
    return [mathv('staff'+str(t),0) for t in range(6)]+['every_owned_planet = { root = { '+block([inc('staff'+str(i),'prev.value:sst_staff'+str(i)) for i in range(6)])+' } }',
        Cond('is_nomadic = yes',mathv('staff2','sst_staff5'))]
# Enumerate every subset, compare lexicographically, never charge an already active edict twice.
from itertools import combinations
names09=['电量补贴','农业补贴','采矿补贴','冶金补贴','舰队霸权','研究补贴']
english09=['Energy','Farming','Mining','Forges','Fleet supremacy','Research']
bases09=['capacity_subsidies','farming_subsidies','mining_subsidies','forge_subsidies','fleet_supremacy','research_subsidies']
prereq09=['tech_power_hub_1','tech_food_processing_1','tech_mineral_purification_1','tech_global_production_strategy','tech_doctrine_fleet_size_1','tr_discovery_databank_uplinks']
edsteps=calc_price()+capacity()+staffing()+[
    mathv('income','value:sst_flow_unity'),mathv('reserve','value:sst_stock_unity'),mathv('trade','value:sst_flow_trade'),
    mathv('su','sst_income'),low('su'),mathv('st','sst_trade'),low('st'),
    mathv('unitcost','trigger:empire_sprawl_over_cap',('*',.01),('+',1)),
    mathv('signup',1,('+','modifier:edicts_cost_mult')),low('signup'),
    mathv('keep',1,('+','modifier:edicts_upkeep_mult')),low('keep'),
    mathv('fund','modifier:country_edict_fund_add'),mathv('fundscale',1,('+','modifier:country_edict_fund_mult')),low('fundscale'),
    'multiply_variable = { which = sst_fund value = sst_fundscale }',rd('fund',1),
    mathv('pickset',0),mathv('paid',0),mathv('bill',0),mathv('overhead',0),mathv('found',0)]
deficits=['OR = { sst_low_energy = yes resource_income_compare = { resource = energy value < 0 } }',
          'OR = { sst_low_food = yes sst_need_food = yes resource_income_compare = { resource = food value < 0 } }',
          'resource_income_compare = { resource = minerals value < 0 }',
          'sst_forge_input = no OR = { sst_need_alloys = yes resource_income_compare = { resource = alloys value < 0 } }',
          check('yards','>',0)+' '+check('short','>',0),'sst_science_input = no']
all_edicts09=set()
for i,(ed,pre,need) in enumerate(zip(bases09,prereq09,deficits)):
    suffix=str(i)
    variants09=[ed]+([ed+'_wilderness'] if i!=4 else [])+([ed+'_nomadic'] if i==2 else [])
    all_edicts09.update(variants09)
    active='OR = { '+' '.join('has_edict = '+k for k in variants09)+' }'
    unlock09=('has_tradition = ' if i==5 else 'has_technology = ')+pre
    staffed=check('staff'+str(4 if i==5 else i),'>',0) if i!=4 else check('yards','>',0)
    # 0 locked, 1 no workers, 2 available, 3 requested, 4 already active
    edsteps += [mathv('status'+suffix,0),Cond(active,mathv('status'+suffix,4),
        Cond(unlock09,Cond(staffed,Cond(need,mathv('status'+suffix,3),mathv('status'+suffix,2)),mathv('status'+suffix,1)))),
        mathv('drain'+suffix,'sst_staff'+str(4 if i==5 else i) if i!=4 else 0,('*',.005 if i<3 else .01))]
# More urgent targets covered first. Equal counts prefer resource security, then defense, then science.
subsets=[s for size09 in range(6,0,-1) for s in combinations(range(6),size09)]
subsets.sort(key=lambda a:(-sum(t<5 for t in a),-len(a),a))
for idx09,chosen09 in enumerate(subsets,1):
    price09=sum(10 if x==4 else 30 for x in chosen09)
    guard=check('found','=',0)+' '+' '.join(check('status'+str(x),'=',3) for x in chosen09)
    inspect09=[mathv('start','sst_unitcost',('*',price09),('*','sst_signup')),
               mathv('month','sst_unitcost',('*',price09),('*','sst_keep')),
               mathv('loss',0,*[('+','sst_drain'+str(x)) for x in chosen09])]
    feasible=check('start','<=','sst_reserve')+' '+check('month','<=','sst_su')+' '+check('loss','<=','sst_st')
    inspect09.append(Cond(feasible,block([mathv('found',1),mathv('pickset',idx09),mathv('paid','sst_start'),mathv('bill','sst_month'),mathv('overhead','sst_loss')])))
    edsteps.append(Cond(guard,block(inspect09)))
edsteps+=[mathv('leftunity','sst_income',('-','sst_bill')),mathv('lefttrade','sst_trade',('-','sst_overhead')),
          mathv('u30','sst_unitcost',('*',30),('*','sst_keep')),mathv('u10','sst_unitcost',('*',10),('*','sst_keep'))]
edsteps.extend(rd(x,2) for x in ('paid','bill','overhead','leftunity','lefttrade','u30','u10'))
details=nav(511,'哪些法令被排除了？','Eligibility and costs')
edtext=[]
for i,x in enumerate([()]+subsets):
    z='、'.join(names09[j] for j in x) or '暂不新增法令'
    e=', '.join(english09[j] for j in x) or 'No additions'
    edtext.append((check('pickset','=',i),
      '§Y'+z+'§!\\n估计启动 [Root.sst_paid] 凝聚力，每月 [Root.sst_bill] 凝聚力和 [Root.sst_overhead] 贸易。\\n开启后月净凝聚力约 [Root.sst_leftunity]，月净贸易约 [Root.sst_lefttrade]。\\n六项共 64 种组合。先覆盖更多紧缺产线或造舰瓶颈，再兼顾科研。只算新增支出，不预支法令经费或增产收益。\\n岗位按每百人基础维护估算。实际报价以法令页为准。不会自动开启。',
      e+'\\nEstimated start [Root.sst_paid] unity. Monthly [Root.sst_bill] unity and [Root.sst_overhead] trade.\\nAfterwards [Root.sst_leftunity] unity, [Root.sst_lefttrade] trade per month.\\n64 subsets. Cover more shortages first, then research. No fund credit or expected gains. Baseline job costs. Check actual quote. No changes.'))
cpage(510,'法令组合 · 保住月结余','Edicts within income',edtext,edsteps,[combined,details,science,warback,strategy,close])
def statusrow(names):
    return '\\n'.join('   '.join(names[i]+' [Root.sst_status'+str(i)+']' for i in range(start,start+2)) for start in (0,2,4))
cpage(511,'法令 · 为什么没选？','Edict eligibility',(
    '0 缺前置　1 缺在岗人手或造舰位　2 暂无目标\\n3 进入预算比较　4 已开启\\n'+statusrow(names09)+'\\n补贴每项约 [Root.sst_u30] 凝聚力／月，舰队霸权约 [Root.sst_u10]。估计经费总额 [Root.sst_fund]，不等同可用余额。\\n铸造需全球生产策略。科研需发现传统的数据库上行链路。并列时依次保能源、食物、矿物、合金、造舰。',
    '0 locked   1 no staff/yard   2 not targeted\\n3 considered   4 active\\n'+statusrow(english09)+'\\nSubsidies [Root.sst_u30] unity/mo each. Fleet [Root.sst_u10]. Gross fund estimate [Root.sst_fund], not remaining. Ties favor energy, food, minerals, alloys, yards in order.'),edsteps,[solver,strategy,close])
exec(compile((home/'research09.py').read_text(encoding='utf8'),'research09.py','exec'))
