"""Research tradeoffs. Relative progress, not a claim of access to a live research queue."""
subjects09=['physics','society','engineering']
scientific=national_size()+[mathv('global','modifier:all_technology_research_speed'),
    mathv('marg',1,('+','modifier:empire_size_colonies_mult')),low('marg'),
    mathv('mul',1,('+','modifier:empire_size_mult')),low('mul'),
    mathv('add','sst_marg',('*',20),('*','sst_mul')),
    mathv('newtax','sst_size',('+','sst_add'),('-',100)),low('newtax'),
    mathv('diff','sst_newtax',('-','sst_taxable'),('*',.002),('*','sst_impact'),('*','sst_tech'),('/','sst_techmul')),
    mathv('lowest',-1),mathv('slow',0)]
for j,subject in enumerate(subjects09):
    a=str(j)
    scientific.extend([mathv('raw'+a,'value:sst_flow_'+subject+'_research'),low('raw'+a),
        mathv('ratio'+a,1,('+','sst_global'),('+','modifier:country_'+subject+'_tech_research_speed')),low('ratio'+a),
        mathv('pct'+a,'sst_ratio'+a,('-',1),('*',100)),
        mathv('eff'+a,'sst_raw'+a,('*','sst_ratio'+a),('/','sst_techmul')),
        mathv('breakeven'+a,'sst_raw'+a,('*','sst_diff')),
        Cond('OR = { '+check('lowest','<',0)+' '+check('eff'+a,'<','sst_lowest')+' }',block([mathv('lowest','sst_eff'+a),mathv('slow',j)]))])
display09=scientific+[rd(k+str(j),2) for k in ('raw','pct','eff','breakeven') for j in range(3)]+[rd('techpct',2),rd('add',2)]
tri09=['物理','社会','工程']
def rl09(lang):
    return '\\n'.join(z+'   '+' / '.join('[Root.sst_'+k+str(j)+']' for k in ('raw','pct','eff','breakeven')) for j,z in enumerate((tri09,['Phys','Soc','Eng'])[lang]))
lab=nav(513,'新增研究岗位怎么分？','Allocate research jobs')
technology09=nav(514,'关键科技与前置','Technology gates')
cpage(512,'科研 · 算上研究速度','Research progress',[(check('slow','=',j),
  '月产 / 速度加成% / 扣除规模后的等效进度 / 新殖民地持平需增产\\n'+rl09(0)+'\\n相同基础成本下，当前最慢为'+name+'。规模使费用上升 [Root.sst_techpct]%，新殖民地单项规模约 +[Root.sst_add]。\\n未计门类加成、已储存科研、项目进度、人口和新区划。不是当前科技的完工倒计时。',
  'Output / speed % / size-adjusted progress / additional output to offset one colony\\n'+rl09(1)+'\\nLowest at equal cost, '+subjects09[j]+'. Tech cost +[Root.sst_techpct]%, one colony adds [Root.sst_add] size. Excludes categories, stored points, progress, districts and added pops.') for j,name in enumerate(tri09)],display09,[combined,lab,technology09,solver,paths,strategy,close])
# Complete search on three new 100-workforce groups. Maximize the weakest discipline,
# then the sum at the same capacity. Conservatively require enough current upkeep income.
labsteps=scientific+[mathv('bestmin',-1),mathv('bestsum',-1),mathv('bestcase',0),
    mathv('supply',0),mathv('costlab',0)]
for gate,r,per in [('is_hive_empire = yes','minerals',4),('is_machine_empire = yes','energy',3),('is_gestalt = no','consumer_goods',1.5)]:
    labsteps.append(Cond(gate,block([mathv('supply','value:sst_flow_'+r),mathv('costlab',per*3)])))
allocations=[(x,y,3-x-y) for x in range(4) for y in range(4-x)]
for i,allocation in enumerate(allocations,1):
    testset=[mathv('worst',-1),mathv('sum',0)]
    for j,count in enumerate(allocation):
        a=str(j)
        testset.extend([mathv('new','sst_raw'+a,('+',3*count),('*','sst_ratio'+a),('/','sst_techmul')),
               inc('sum','sst_new'),Cond('OR = { '+check('worst','<',0)+' '+check('new','<','sst_worst')+' }',mathv('worst','sst_new'))])
    win='OR = { '+check('worst','>','sst_bestmin')+' AND = { '+check('worst','=','sst_bestmin')+' '+check('sum','>','sst_bestsum')+' } }'
    testset.append(Cond(win,block([mathv('bestcase',i),mathv('bestmin','sst_worst'),mathv('bestsum','sst_sum')])))
    labsteps.append(Cond(check('costlab','>',0)+' '+check('supply','>=','sst_costlab'),block(testset)))
labsteps.extend([mathv('missing','sst_costlab',('-','sst_supply')),low('missing'),rd('missing',2),rd('bestmin',2),rd('lowest',2)])
labrows=[(check('bestcase','=',0),'当前净产无法支撑三组基础维护，约差 [Root.sst_missing]／月。常规用消费品，智械用能量，蜂巢用矿物。特殊配方需单独核对。','Cannot cover three groups. Missing [Root.sst_missing]/mo. Goods for regular, energy for machines, minerals for hives.')]
for i,(p,s,e) in enumerate(allocations,1):
    labrows.append((check('bestcase','=',i),
       f'物理 {p} 组　社会 {s} 组　工程 {e} 组\\n最慢学科等效进度 [Root.sst_lowest] → [Root.sst_bestmin]／月。\\n把 300 现有劳动力按百人分三组，穷举 10 种分法。先提高最慢一系，再比较三系之和。\\n每组按基础产出 3，冻结规模和速度。只扣基础维护，不计调岗损失、加成和空位。适合均衡研究，专项冲刺需另选方向。',
       f'Physics {p}, society {s}, engineering {e} groups.\\nWeakest subject [Root.sst_lowest] to [Root.sst_bestmin] per month.\\nAll 10 allocations of 3 groups of 100 workforce. Maximize the minimum then the sum. Base output 3. Fixed size and speed. No vacancy, transfer costs or output bonuses.'))
cpage(513,'三组研究岗位 · 均衡方案','Balanced research staffing',labrows,labsteps,[science,officers,solver,strategy,close])
tech09=['tech_administrative_ai','tech_self_aware_logic','tech_global_production_strategy','tech_advanced_metallurgy_1','tech_refit_standards','tech_mega_shipyard']
techeval=[]
for j,techid in enumerate(tech09):
    techeval.append(Cond('has_technology = '+techid,mathv('tech'+str(j),2),
                        Cond('can_research_technology = '+techid,mathv('tech'+str(j),1),mathv('tech'+str(j),0))))
techline='\\n'.join('    '.join('$'+tech09[x]+'$ [Root.sst_tech'+str(x)+']' for x in range(k,k+2)) for k in range(0,len(tech09),2))
def joint_plan():
    # First minimize the number of foundry groups covering the selected scenario.
    # Then price the marginal draw for three more research groups on the same resource.
    calc=calc_price()+capacity()+[mathv('yield',3),mathv('burn',6),mathv('input','value:sst_flow_minerals'),
       Cond('is_robot_empire = yes',block([mathv('yield',4),mathv('burn',8)])),
       Cond('is_catalytic_empire = yes',block([
           mathv('input','value:sst_flow_food'),
           mathv('foodbill','sst_warf',('/',3)),sub('input','sst_foodbill'),
           mathv('burn',9),mathv('yield',3.75),Cond('is_robot_empire = yes',block([mathv('yield',5),mathv('burn',12)]))])),
       mathv('gapq','sst_wara',('-','value:sst_q_alloys')),low('gapq'),
       mathv('unitq','sst_yield',('*',3)),mathv('target','sst_gapq',('/','sst_unitq')),ceil('target'),
       mathv('afford','sst_input',('/','sst_burn')),floor('afford'),low('afford'),
       mathv('feasible','sst_target'),Cond(check('afford','<','sst_target'),mathv('feasible','sst_afford')),
       mathv('draw','sst_target',('*','sst_burn')),mathv('balance','sst_input',('-','sst_draw')),
       mathv('unfilled','sst_feasible',('*',-1),('*','sst_yield')),mathv('permo','sst_gapq',('/',3)),inc('unfilled','sst_permo'),low('unfilled'),
       mathv('labroom','value:sst_flow_consumer_goods',('-',4.5)),
       Cond('is_machine_empire = yes',mathv('labroom','value:sst_flow_energy',('-',9))),
       Cond('is_hive_empire = yes',mathv('labroom','value:sst_flow_minerals',('-',12))),
       Cond('is_hive_empire = yes is_catalytic_empire = no',sub('labroom','sst_draw')),
       mathv('lacklab',0,('-','sst_labroom')),low('lacklab'),
       mathv('postforge','sst_target',('*','sst_yield'),('+','value:sst_flow_alloys')),
       mathv('extrafood','sst_warf',('/',3),('-','value:sst_flow_food')),low('extrafood')]
    calc.extend(rd(t,2) for t in ['unfilled','lacklab','postforge','balance','extrafood','labroom','permo'])
    cases=[]
    for gate,z,e in [('is_catalytic_empire = no','矿物','minerals'),('is_catalytic_empire = yes','食物','food')]:
        for t,zz,ee in match_group([
            (check('origin','=',0),'未识别可补造舰种，只核算日常缺口。','Unpriced scenario. Operations only.'),
            (check('target','>','sst_afford'),'先增产原料，当前月结余无法长期补齐合金。','Raise inputs before expanding foundries.'),
            (check('extrafood','>',0),'基础合金能补，另有造舰食物缺口。','Alloy plan fits. Fleet food still short.'),
            (check('labroom','<',0),'先满足补舰，再解决研究岗位维护。','Preserve replacements. Research upkeep would run short.'),
            (check('short','>',0),'原料允许再扩科研，但船坞工时不足。','Inputs permit research, yard throughput falls short.'),
            ('always = yes','基础原料预算允许同时补舰和新增三组研究岗位。','Inputs cover replacement and three research groups.')]):
            cases.append((gate+' '+t,zz+'\\n月合金差 [Root.sst_permo]，最少新增 [Root.sst_target] 组冶金岗位，月耗 '+z+' [Root.sst_draw]。按月结余可养 [Root.sst_afford] 组，按可养上限补产后仍缺 [Root.sst_unfilled] 合金。造舰另缺食物 [Root.sst_extrafood]／月。\\n若先补足目标再加三组科研，研究原料月余 [Root.sst_labroom]。\\n每组 100 劳动力，只算基础配方。未计空岗、人力来源、特质和设施维护。按战争经济选定的损失估算。',
              ee+'\\nAlloy gap [Root.sst_permo]/mo. Minimum [Root.sst_target] new groups, [Root.sst_draw] '+e+'/mo. Current surplus supports [Root.sst_afford]. Residual alloy gap [Root.sst_unfilled]. Fleet food short [Root.sst_extrafood].\\nResearch input after target and three lab groups [Root.sst_labroom]/mo. Base recipes per 100 workforce. No vacancy, staffing, trait or building effects. Uses war scenario.'))
    cpage(515,'军工和科研 · 共用原料预算','Shared input budget',cases,calc,[lab,solver,warback,science,strategy,close])
joint_plan()
cpage(514,'科技 · 别把前置当成抽卡','Key technologies',(
   '0 未通过可研检查　1 可研　2 已拥有\\n'+techline+'\\n管理型人工智能 提速 5 个百分点，同时增加研究岗位维护。陶瓷合金提高冶金岗位产出 5 个百分点。改装标准提高造舰速度 10 个百分点、降低舰船维护 5 个百分点。\\n以上为常规效果，兽群等有替换。可研不代表已抽到。',
   '0 unavailable   1 researchable   2 owned\\n'+techline+'\\nAdministrative AI increases speed and researcher upkeep. Metallurgy adds 5 points to metallurgist production. Refit Standards adds 10 points to yard speed and cuts ship upkeep 5 points. Standard effects, special empires may differ. Not a draw prediction.'),techeval,[science,solver,warback,strategy,close])
