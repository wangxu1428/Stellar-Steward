"""On-demand actual options, strictly separate from researchable route previews."""
from collections import Counter as _HandCounter
_HA=('physics','society','engineering')
_HN=(('物理','Physics'),('社会','Society'),('工程','Engineering'))
_HG={
 'research':('科研与后续选牌','Science and access',16),
 'energy':('能源供给','Energy supply',9),
 'minerals':('原料与建设','Raw materials',12),
 'food':('食物与生物产能','Food and bio supply',8),
 'goods':('消费品供应','Consumer goods',9),
 'fleet':('军事与舰队配套','Fleet development',9),
 'alloys':('冶金与造船产能','Metallurgy and yards',14),
 'unity':('治理与传统','Government and traditions',10),
 'other':('按费用和后续选择估算','Cost and follow-ups only',0),
}
def hand15_class(key):
    name=key.removeprefix('tech_')
    for role,pattern in [
        ('research',r'administrative_ai|sapient_ai|positronic_implants|self_aware_logic|(?:physics|engineering|society|space_science|basic_science_lab)_\d+|global_research_initiative|science_nexus'),
        ('unity',r'.*bureaucracy|planetary_unification|colonial_centralization|unity_of_purpose|ascension_theory|galactic_administration'),
        ('energy',r'power_plant_\d+|power_hub_\d+'),
        ('minerals',r'(?:mining|mineral_purification)_\d+'),
        ('food',r'eco_simulation|gene_crops|nano_vitality_crops|nutrient_replication|food_processing_\d+'),
        ('goods',r'(?:luxuries|civilian_industries)_\d+'),
        ('alloys',r'advanced_metallurgy_\d+|alloys_\d+|global_production_strategy|mega_shipyard|refit_standards'),
        ('fleet',r'doctrine_(?:navy|fleet)_size_\d+|destroyers|frigates|cruisers|battleships|titans|juggernaut|harbingers|stingers|ground_defense_planning|(?:lasers|mass_drivers|strike_craft|missiles|swarmer_missiles|disruptors|ship_armor|shields|starbase|combat_computers|arc_emitter|afterburners|thrusters|sensors|point_defense|flak_batteries|energy_lance|mass_accelerator)_\d+|(?:corvette|destroyer|cruiser|battleship|mauler|weaver|harbinger|stinger)_build_speed')]:
        if re.fullmatch(pattern,name):return role
    return 'other'

def _hand15_areas():
    # A base tech can move to Society on the biological ship path.
    swaps={}
    for path in sorted((game/'common/technology').glob('*.txt')):
        _,ts=dt12_fields(db(path.relative_to(game/'common')))
        for key,definitions in ts.items():
            _,blocks=dt12_fields(definitions[0])
            for change in blocks.get('technology_swap',[]):
                simple,sub=dt12_fields(change)
                if 'area' in simple:
                    assert ' '.join(sub['trigger'][0].split())=='country_uses_bio_ships = yes'
                    swaps[key]=simple['area']
    return swaps

hand15_swaps=_hand15_areas()
hand15_keys=tuple(t['key'] for t in tech12_rows)
hand15_links=_HandCounter(p for child,p,g in dt12_edges)
hand15_direct={r['key']:r for r in tech10_rows if sum(x['key']==r['key'] for x in tech10_rows)==1 and not r['gate']}
_HH={
 'tech_physics_1':('准备建设物理实验室且有人手时更值。暂时不能开工，先比较研究站。','Prefer if you can build and staff a physics lab. Otherwise compare station output.'),
 'tech_space_science_1':('研究站产出 +10%。已有多座研究站时更快见效。','Research station output +10%. Best with productive stations already running.'),
 'tech_doctrine_navy_size_1':('接近舰容上限时优先。舰容宽裕时再看地面防御或经济。','Prioritize near the naval cap. With headroom, compare defense or economy.'),
 'tech_ground_defense_planning':('守军伤害 +33%。有士兵岗位或准备守要塞时更值。','Defense army damage +33%. Favor on soldier-heavy or exposed worlds.'),
 'tech_ship_armor_2':('主力靠装甲承伤且付得起改装时更值。敌方穿甲时下调。','Prefer for armor-heavy fleets you can afford to refit. Less useful against bypass.'),
 'tech_mass_drivers_2':('实弹舰较多、对方依赖护盾时可提前。','Prefer if your kinetic ships face shield-heavy opponents.'),
 'tech_lasers_2':('已有激光舰、对手重甲时可提前。','Prefer for laser fleets facing armor.'),
 'tech_strike_craft_1':('有机库平台或近期打算上航母时更值。','Favor with available hangars or an imminent carrier transition.'),
}

def hand15_base(i):
    r=tech12_rows[i]
    # Never substitute zero months for missing cost or an unobserved repeat level.
    cheap=0 if r['cost']<=0 or r['flags']&2 else max(0,12-int(r['cost']//1000))
    return 10+cheap+min(12,hand15_links[i]*2)+_HG[hand15_class(r['key'])][2]

def hand15_steps(compare=False):
    steps=plan_prefs()
    if compare:
        steps.extend(group49_init())
    for role in _HG:
        var='hc'+role
        steps.append(mathv(var,0))
        def boost(condition,n):
            steps.append(Cond(condition,mathv(var,'sst_'+var,('+',n))))
        if role in ('energy','minerals','food','goods','alloys'):
            boost('sst_low_'+('consumer_goods' if role=='goods' else role)+' = yes',55)
        if role=='food':boost('country_uses_bio_ships = yes',10)
        if role in ('fleet','alloys'):
            boost('is_at_war = yes',16)
        if role in PREFERENCE49:
            mode=PREFERENCE49[role]
            boost(p10mode(mode),BONUS49[mode])
    for s in 'pse':
        steps.extend(mathv('hc'+s+j,0) for j in ('count','id','score','alt','next','busy'))
    steps.extend([mathv('hcscore',0),mathv('hcid',0)])
    def rank(area,role):
        v='hc'+area[0]
        newtop=block([mathv(v+'alt','sst_'+v+'id'),mathv(v+'next','sst_'+v+'score'),
                      mathv(v+'id','sst_hcid'),mathv(v+'score','sst_hcscore')])
        alt=block([mathv(v+'alt','sst_hcid'),mathv(v+'next','sst_hcscore')])
        return block(([group49_record(area,role)] if compare else [])+
                     [mathv(v+'count','sst_'+v+'count',('+',1)),
                      Cond(check('hcscore','>','sst_'+v+'score'),newtop,
                           Cond(check('hcscore','>','sst_'+v+'next'),alt))])
    for i,r in enumerate(tech12_rows):
        key=r['key']
        area=r['area']
        def split(fn):
            return (Cond('country_uses_bio_ships = yes',fn(hand15_swaps[key]),fn(area))
                    if key in hand15_swaps else fn(area))
        evaluate=block([mathv('hcid',i+1),mathv('hcscore',hand15_base(i),('+','sst_hc'+hand15_class(key))),
                        split(lambda a:rank(a,hand15_class(key)))])
        busy=split(lambda a:mathv('hc'+a[0]+'busy',1))
        # Do not use can_research_technology as a proxy for this hand.
        steps.append(Cond('has_tech_option = '+key,Cond('is_researching_technology = '+key,busy,
            Cond('NOT = { has_technology = '+key+' }',evaluate) if not r['flags']&2 else evaluate)))
    return steps

def hand15_init():
    steps=hand15_steps()
    home=nav(1401,'这轮科技怎么选？','Current research options')
    picks=[nav(1402+i,z+' · 看首选',e+' · Top pick') for i,(z,e) in enumerate(_HN)]
    backs=[nav(1405+i,z+' · 看备选',e+' · Alternative') for i,(z,e) in enumerate(_HN)]
    overview=[]
    for m,(zh,en) in enumerate((('均衡','Balanced'),('科研','Science'),('战备','Military'),('传统与飞升','Traditions'))):
        overview.append((p10mode(m),'当前目标　§Y'+zh+'§!\\n当前备选数（不含正在研究）\\n物理 [Root.sst_hcpcount]　社会 [Root.sst_hcscount]　工程 [Root.sst_hcecount]\\n\\n只看本轮实际出现的科技。优先处理半年内的缺口，再看目标、战况、基础费用和后续选择。分值仅作同系排序，非收益率。不会切换在研项目。',
            'Goal   §Y'+en+'§!\\nOther available cards\\nPhysics [Root.sst_hcpcount]   Society [Root.sst_hcscount]   Engineering [Root.sst_hcecount]\\n\\nOnly current offers. Pressure, goal, war, base cost and follow-ups inform within-field scores. No project changes.'))
    cpage(1401,'本轮科研 · 三系选牌','Research · Current hand',overview,steps,
          picks+[B(602,'sst_nav_602'),B(1601,'sst_nav_1601'),B(701,'sst_joint_home'),close])
    for j,area in enumerate(_HA):
        z,e=_HN[j]
        prefix='hc'+area[0]
        for backup in (False,True):
            sel=prefix+('alt' if backup else 'id')
            n=prefix+('next' if backup else 'score')
            desc=[(p10eq(sel,0),'本系没有可比较的'+('第二张牌。' if backup else '候选。')+'已在研究的项目不参与换牌推荐。新牌出现后再打开。','No '+('second ' if backup else '')+'eligible card. Active research is excluded. Reopen when the hand changes.')]
            for i,r in enumerate(tech12_rows):
                key=r['key']
                if area not in (r['area'],hand15_swaps.get(key)):continue
                zh,en,_=_HG[hand15_class(key)]
                detail=hand15_direct.get(key)
                if detail:zh+=' · '+detail['zh'];en+=' · '+detail['en']
                if key in _HH:
                    zh+='\\n'+_HH[key][0]
                    en+='\\n'+_HH[key][1]
                nxt=[tech12_rows[c]['key'] for c,parent,_ in dt12_edges if parent==i]
                if nxt:
                    zh+='\\n后续示例　$'+nxt[0]+'$（还需其他条件）'
                    en+='\\nFollow-up   $'+nxt[0]+'$ (conditions apply)'
                cost='?' if r['cost']<=0 or r['flags']&2 else str(int(r['cost']))
                label='§G$'+key+'$§!　[Root.sst_'+n+']'
                desc.append((p10eq(sel,i+1),label+' 分\\n'+zh+'\\n基础费用 '+cost+'　后续关联 '+str(hand15_links[i])+' 项\\n基础分 '+str(hand15_base(i))+'，其余来自目标和局势。\\n同分按内部编号排序。未计当前研究进度，换项前请核对。',label+' pts\\n'+en+'\\nBase cost '+cost+'   Follow-ups '+str(hand15_links[i])+'\\nBase score '+str(hand15_base(i))+', plus goal and situation. Ties by ID. Check progress before switching.'))
            cpage((1405 if backup else 1402)+j,z+(' · 备选' if backup else ' · 首推'),e+(' · Alternative' if backup else ' · Top pick'),desc,steps,
                  ([picks[j]] if backup else [
                      B(1405+j,L('sst_cardtie_'+str(j),'同分并列 · 查看另一张','Tied · Compare the other card'),
                        when=p10gt(prefix+'alt')+' '+p10eq(prefix+'score','sst_'+prefix+'next')),
                      B(1405+j,'sst_nav_'+str(1405+j),
                        when=p10gt(prefix+'alt')+' '+check(prefix+'score','>','sst_'+prefix+'next'))])+
                  [B(1408+j,L('sst_cf_compare','对比四种目标','Compare four goals')),
                   home,B(602,'sst_nav_602'),B(701,'sst_joint_home'),close])
