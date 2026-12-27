# Country events only. No native preference writes, automatic designs, build orders or recurring calls.
from hulls import plans,volley
ship_pages=set()
def fleetpage(i,title,eng,descs,steps,options):
    assert i not in ship_pages
    ship_pages.add(i)
    render(i,title,eng,descs,steps,options)
    events[-1]=events[-1].replace('carrier_event = {','country_event = {').replace('trigger = { exists = owner owner = { is_ai = no } }','trigger = { is_ai = no }')
def nav(i,cn,en):return B(i,L('sst_nav_'+str(i),cn,en))
def unlock(k):
    p=plans[k]
    return ' '.join([branch(k)]+['has_technology = '+r for r in p.req])
def branch(k):
    if plans[k].bio:return 'country_uses_bio_ships = yes is_beastmasters_empire = no has_biogenesis_dlc = yes'
    s='uses_standard_ship_sizes = yes country_uses_bio_ships = no'
    if k.startswith('f'):s+=' has_first_contact_dlc = yes'
    if k=='b1':s+=' NOR = { has_policy_flag = ai_outlawed '+' '.join(f'has_global_flag = ghost_signal_{i}_flag' for i in range(1,6))+' }'
    return s
L('edict_sst_fleet_report','智能托管 · 舰船参谋','Stellar Steward · Ship advisor')
L('edict_sst_fleet_report_desc','按科技和库存比较图纸，推演交战和补舰。确认后才请求加入设计。','Compare designs, battle scenarios and replacements. Confirm to request a design.')
L('sst_fleet_read','预览设计与对敌方案。免费，一天后到期。','Preview plans and matchups. Free for one day.')
emit('common/edicts/sst_blueprints.txt','''
sst_fleet_report = {
    length = 1
    icon = "GFX_edict_type_policy"
    resources = { category = edicts }
    potential = { is_ai = no }
    effect = { custom_tooltip = sst_fleet_read hidden_effect = { country_event = { id = sstew.201 } } }
    ai_weight = { weight = 0 }
}''')
emit('common/global_ship_designs/sst_designs.txt','\n\n'.join(p.ship() for p in plans.values()))
fleetback=nav(201,'返回舰船参谋','Ship advisor')
preview={k:210+i for i,k in enumerate(plans)}
def link(k):
    p=plans[k]
    return B(preview[k],L('sst_view_'+k,p.label,p.title))
ms=nav(202,'护卫舰 · 同预算比齐射','Corvettes · Volley comparison')
cl=nav(203,'伏击、巡洋和据点防御','Ambush, cruisers and platforms')
bb=nav(204,'战列舰与远程支援','Battleships and support')
bi=nav(205,'生物舰、兽群与特殊舰','Bioships, fauna and special ships')
ct=nav(206,'按对手选配置','Matchups')
duels=nav(230,'交战推演 · 损失与补舰','Battle lab · Replacements')
mixed=nav(227,'同预算混编 · 最大齐射','Mixed volley by budget')
escorts=nav(226,'截弹、直射、穿透与风筝','Escort variants')
overview='\\n\\n图纸会保留战术留空。查看成本和科技后，可单独确认加入本国设计。不会切换自动生成、升级舰队或花费库存。\\n算价未计帝国折扣和维护，数量为现有材料上限。'
ov='\\n\\nIntentional gaps are kept. Preview and confirm one design at a time. No auto-design toggle, refit or spending. Counts are stock limits at base prices before modifiers and upkeep.'
fleetpage(201,'智能托管 · 舰船参谋','Stellar Steward · Ship advisor',match_group([(t,z+overview,e+ov) for t,z,e in [
    ('is_beastmasters_empire = yes','本局为兽群路线，先看特殊舰建议。','Fauna route. See special ships.'),
    ('country_uses_bio_ships = yes','本局使用生物舰，先看哨戒颚蚁与孵后分工。','See mauler and harbinger roles for bioships.'),
    ('uses_standard_ship_sizes = no','暂未匹配常规船型，请看特殊舰和对手建议。','Special hulls. See special ships and matchups.'),
    (unlock('c1'),'本国已满足水晶动能航母巡洋的科技门槛。对中期普通敌人优先看它。','Crystal carrier tech met. Consider it for midgame opponents.'),
    (unlock('c0'),'先进航母电脑已就绪，可看不消耗水晶的巡洋方案。','Advanced carrier available. See the crystal-free variant.'),
    (unlock('m1'),'已能配蜂拥导弹护卫。遇密集点防先换战术。','Swarm corvette available. Change tactics against heavy PD.'),
    ('always = yes','先看护卫或平台。预览会提示当前缺少的一项科技。','Start with corvettes or platforms. Preview shows a missing technology.')]]),[],[duels,ms,cl,bb,bi,ct,close])
# Equal-stock comparison. Rank the volley of an affordable whole fleet, not a single expensive hull.
calc=[mathv('top',0),mathv('winner',0),mathv('stash','value:sst_stock_alloys'),mathv('reserve','value:sst_in_six_alloys'),
      Cond(check('reserve','<','sst_stash'),mathv('stash','sst_reserve')),low('stash'),'floor_variable = sst_stash']
rz=[];re_=[]
for j in range(1,4):
    k='m'+str(j);cost=int(plans[k].cost['alloys'])
    n='n'+k;v='v'+k
    calc+=[mathv(n,0),mathv(v,0),Cond(unlock(k),block([
        mathv(n,'sst_stash',('/',cost)),'floor_variable = sst_'+n,
        mathv(v,'sst_'+n,('*',round(volley(j,.60,0),4))),rd(v,2),
        Cond(check(v,'>','sst_top'),block([mathv('top','sst_'+v),mathv('winner',j)]))]))]
    rz.append(f'{j} 级　{cost} 合金　[Root.sst_{n}] 艘　[Root.sst_{v}]')
    re_.append(f'T{j}   {cost} alloys   [Root.sst_{n}] ships   [Root.sst_{v}]')
cz='预留半年缺口后可用 [Root.sst_stash] 合金。按目标闪避 60%、无拦截、基础命中与追踪估算。\\n导弹　单价　可造数　全队单轮期望\\n'+'\\n'.join(rz)+'\\n未解锁或材料不足计零。忽略指挥上限、加成、抵达时间与过量伤害。\\n'
ce='[Root.sst_stash] alloys after 6 months of deficit reserves, 60% evasion, no PD. Tier, cost, affordable ships, fleet volley\\n'+'\\n'.join(re_)+'\\nZero if locked or unaffordable. No command cap, buffs, travel time or overkill.\\n'
fleetpage(202,'蜂拥护卫 · 同预算齐射','Swarm volley by budget',[(check('winner','=',j),cz+(f'§G纯编齐射选 {j} 级。§!' if j else '当前没有可负担的已解锁方案。'),ce+(f'Best single tier T{j}.' if j else 'No affordable unlocked option.')) for j in range(4)],calc,[mixed,escorts,link('m1'),link('m2'),link('m3'),fleetback,close])
fleetpage(203,'伏击、巡洋和据点','Ambush or area defense',(
    '§Y大型单体§!　隐形后贴近，用鱼雷开火。轻型版省合金，再生版适合连续出击。\\n§Y中期机动战§!　锁定先进航母电脑，靠侦察机拉开距离。没水晶就用常规甲。\\n§Y固定防线§!　对手有大量小艇和舰载机时再补防御平台。普通驱逐舰在参考图中没有成案，暂不导入。',
    'Ambush large targets from cloak. Repair saves return trips.\\nKite midgame threats with advanced carrier control. Use regular armor if crystals are scarce.\\nConsider platforms against small craft. No finished standard destroyer in the reference.'),[],[link(k) for k in ('f0','f1','c0','c1','pd')]+[fleetback,close])
fleetpage(204,'电弧航母与远程支援','Arc carriers and support',(
    '对低硬化目标看电弧航母。优先保留航母电脑。原图建议换炮击后射程加成超过 70% 再考虑改电脑，该阈值尚无实战复核。\\n\\n幽灵信号期间或人工智能被禁时，智能版暂停导入。泰坦用重炮远射，主宰按光环覆盖部署。后两类只作战术参考。',
    'Arc carriers suit low hardening. The reference suggests considering artillery control above a 70% range bonus after swapping. This threshold is untested.\\nSapient import is blocked by Ghost Signal or an AI ban. Titans provide long fire support. Position Juggernauts for aura coverage.'),[],[link('b0'),link('b1'),ct,fleetback,close])
fleetpage(205,'生物舰与特殊舰','Bioships and special hulls',(
    '§Y生物舰§!　颚蚁独立成队。孵后用航母电脑放风筝，刺蜂负责远程，织蛛先帮助其他舰发育。保留成长路线。\\n§Y太空兽群§!　小型晶体、变形虫、虚空虫按物种分队，先试航母电脑。\\n§Y威慑驱逐§!　可从能量与动能 1 比 7 试配，打索林再偏向能量。\\n仅颚蚁提供图纸。其余为原图战术建议。', 
    'Separate maulers. Harbingers kite, stingers fire from range, weavers help growth.\\nSeparate small crystals, amoebas and voidworms by species. Test carrier control.\\nTry 1 energy to 7 kinetic on menacing destroyers. Shift to energy against Scourge. Only maulers have an import here.'),[],[link('bio'),link('biop'),duels,ct,fleetback,close])
def known_enemy(*types):
    return 'any_country = { has_communications = root OR = { '+' '.join('is_country_type = '+a for a in types)+' } }'
ed=known_enemy('extradimensional','extradimensional_2','extradimensional_3')
sw=known_enemy('swarm')
fleetpage(206,'对敌方案 · 按已知情报判断','Known threats and counters',match_group([
    (ed+' '+sw,'已接触异次元与索林，两路应分别配装。','Both known. Split fleets by front.'),
    (ed,'已接触异次元势力，优先看破盾方案。','Known extradimensionals. Check anti-shield.'),
    (sw,'已接触索林，优先看破甲与拦截。','Known Scourge. Check anti-armor and PD.'),
    ('always = yes','按实际参战目标选择。接触信息无法替代对敌方舰队的侦察。','Choose the actual opponent. Contact alone does not reveal loadouts.')]),[],
    [nav(207,'异次元与索林','Unbidden and Scourge'),nav(208,'堕落、肃正与机械女王','Fallen, Contingency and Queen'),fleetback,close])
fleetpage(207,'破盾、破甲与拦截','Layer damage and interception',(
    '§Y异次元§!　原版抽查三种船均装五块灵能盾、无装甲组件。优先考虑远程动能或绕盾，硬化时重算。\\n§Y索林§!　用能量压甲，配点防拦截导弹，留舰载机处理小目标。\\n\\n基础小型武器单发命中均值，按盾、甲、船体排列\\n质量加速炮 15.75 / 5.25 / 10.5\\n红激光 5.5 / 16.5 / 13.75\\n忽略射速、射程与修正。', 
    'Three sampled extradimensional designs have five psi shields and no armor modules. Consider long-range kinetics or bypass against low hardening.\\nScourge calls for energy, PD and fighters.\\nMean landed hit on shield / armor / hull\\nSmall mass driver 15.75 / 5.25 / 10.5\\nRed laser 5.5 / 16.5 / 13.75\\nNo rate, range or modifiers.'),[],[bb,cl,ct,fleetback,close])
fleetpage(208,'硬化、幽灵信号与分队','Hardening and screening',(
    '§Y堕落帝国§!　硬化高时别只靠穿透。单独编组重火力，配屏卫攻站。\\n§Y肃正协议§!　先检查幽灵信号，考虑换掉智能电脑。对低硬化目标用电弧，诱饵与输出分开。\\n§Y机械女王§!　分批接战，避免主力一同承受范围伤害。\\n这些是战术提示，未读取敌舰实时装备。',
    'Fallen Empires can harden. Use heavy hitters and a separate screen.\\nContingency. Check Ghost Signal, downgrade sapient control and separate decoys. Try arcs against low hardening.\\nQueen. Stagger deployment to reduce area losses. No live enemy loadout read.'),[],[bb,ct,fleetback,close])
exec(compile((home/'tactics.py').read_text(encoding='utf8'),'tactics.py','exec'))
returnto={'m':ms,'c':cl,'p':cl,'f':cl,'b':bb}
for k,p in plans.items():
    L(p.name,'参谋 · '+p.label,'SS '+p.title)
    calc=[];labels=[]
    for j,(resource,amount) in enumerate(p.cost.items()):
        labels.append(f'£{resource}£ {amount:g}')
        n='limit'+str(j)
        calc.extend([mathv(n,'value:sst_stock_'+resource,('/',f'{amount:g}')),low(n),'floor_variable = sst_'+n])
        calc.append(mathv('ships','sst_'+n) if not j else Cond(check(n,'<','sst_ships'),mathv('ships','sst_'+n)))
        reserve='safe'+str(j)
        calc.extend([mathv(reserve,'value:sst_in_six_'+resource,('/',f'{amount:g}')),low(reserve),'floor_variable = sst_'+reserve])
        calc.append(mathv('safe','sst_'+reserve) if not j else Cond(check(reserve,'<','sst_safe'),mathv('safe','sst_'+reserve)))
    calc.append(Cond(check('safe','>','sst_ships'),mathv('safe','sst_ships')))
    # First unmet prerequisite is selected in script, without hiding the reference.
    calc+=[mathv('miss',0)]
    for j,r in enumerate(p.req,1):
        calc.append(Cond(check('miss','=',0)+' NOT = { has_technology = '+r+' }',mathv('miss',j)))
    power=' / '.join(f'{v[1]:g}' for v in p.scores)
    price='  '.join(labels)
    z=p.zh+f'\\n\\n单件基础成本 {price}　余电 {power}\\n库存最多 [Root.sst_ships] 件，预留半年现有缺口后 [Root.sst_safe] 件。\\n'
    e=p.en+f'\\nBase {price}   Power left {power}\\nStock limit [Root.sst_ships], after reserving 6 months of current deficits [Root.sst_safe].\\n'
    calc.append(Cond('NOT = { AND = { '+branch(k)+' } }',mathv('miss',-1)))
    calc.append(Cond('has_country_flag = '+p.flag,mathv('miss',-2)))
    hints=[(-2,'本局已请求过这份图纸，请在设计器查看。','Already requested. Check the designer.'),
           (-1,'当前船型、扩展或政策不适合导入。','Check ship type, DLC or policy.'),
           (0,'§G科技满足§!　确认仅请求加入设计，每帝国每款一次。','Tech met. Request once per empire.')]
    hints.extend((j,'缺少科技之一　$'+r+'$','Missing prerequisite   $'+r+'$') for j,r in enumerate(p.req,1))
    gate='is_ai = no '+unlock(k)+' NOT = { has_country_flag = '+p.flag+' }'
    action='create_ship_design = { design = '+p.name+' } add_ship_design = last_created_design set_country_flag = '+p.flag
    btn=B(0,L('sst_add_'+k,'确认加入 · '+p.label,'Add '+p.title),Cond(gate,action),gate)
    dest=bi if p.bio else escorts if k in ('gun','kite','phase','screen') else returnto[k[0]]
    fleetpage(preview[k],p.label,p.title,[(check('miss','=',j),z+zh,e+en) for j,zh,en in hints],calc,[btn,dest,duels,fleetback,close])
