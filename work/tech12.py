"""Technology DAG for this installation. The in-game traversal uses only selected ancestors."""
def dt12_fields(src):
    """Read immediate scalar and block fields, ignoring nested replacements and AI weights."""
    scalar,blocks={},{}
    rx=re.compile(r'(?m)^[ \t]*(\w+)\s*=\s*(\{|".*?"|[^\s{}]+)')
    pos=0
    while True:
        m=rx.search(src,pos)
        if not m:return scalar,blocks
        key,v=m.groups()
        pos=m.end()
        if v!='{':
            scalar[key]=v.strip('"')
            continue
        depth=1
        for b in re.finditer(r'"(?:\\.|[^"\\])*"|[{}]',src[pos:]):
            depth+=(b[0]=='{')-(b[0]=='}')
            if not depth:
                blocks.setdefault(key,[]).append(src[pos:pos+b.start()])
                pos+=b.end()
                break
        else:raise ValueError('Unclosed technology block '+key)

def dt12_catalog():
    rows=[]
    from graphlib import TopologicalSorter
    for f in sorted((game/'common/technology').glob('*.txt')):
        src=db(f.relative_to(game/'common'))
        _,definitions=dt12_fields(src)
        for key,defs in definitions.items():
            assert len(defs)==1,key
            scalar,blocks=dt12_fields(defs[0])
            assert scalar['area'] in subjects09,key
            def number(field):
                raw=scalar.get(field,'-1')
                return float(vanilla_nums.get(raw,raw))
            def contents(tag):return '\n'.join(blocks.get(tag,[]))
            pre=contents('prerequisites')
            alternatives=tuple(tuple(re.findall(r'\w+',s)) for s in re.findall(r'\bOR\s*=\s*\{([^{}]*)\}',pre))
            direct=re.sub(r'\bOR\s*=\s*\{[^{}]*\}','',pre)
            assert not re.sub(r'["\w\s]','',direct),(key,pre)
            mandatory=tuple(re.findall(r'\w+',direct))
            weight=number('weight')
            cost=number('cost')
            tier=number('tier')
            wm,wb=dt12_fields(contents('weight_modifier'))
            fixedzero=weight==0 or ('factor' in wm and float(vanilla_nums.get(wm['factor'],wm['factor']))==0)
            dynamic=bool(wb or 'inline_script' in wm)
            flags=(int(scalar.get('start_tech')=='yes')+2*int('levels' in scalar)+4*int(fixedzero)
                   +8*int('potential' in blocks)+16*int(dynamic)+32*int('technology_swap' in blocks)
                   +64*int(min(cost,tier,weight)<0))
            rows.append(dict(key=key,area=scalar['area'],cost=cost,tier=tier,weight=weight,flags=flags,
                pre=mandatory,anypre=alternatives,gate=' '.join(contents('potential').split()),
                conditional_zero=bool(re.search(r'\bfactor\s*=\s*0(?:\.0+)?(?=[\s}]|$)',contents('weight_modifier'))) and not fixedzero))
    rows.sort(key=lambda r:r['key'])
    index={r['key']:i for i,r in enumerate(rows)}
    assert len(index)==len(rows)
    edges=[(i,index[k],g) for i,r in enumerate(rows) for g,group in enumerate((r['pre'],*r['anypre'])) for k in group]
    assert len(set(edges))==len(edges)
    parents={i:[] for i in range(len(rows))}
    for i,p,g in edges:parents[i].append(p)
    order=list(TopologicalSorter(parents).static_order())
    for i in order:
        r=rows[i]
        r['depth']=1+max((rows[x]['depth'] for x in parents[i]),default=0)
        r['ancestors']=frozenset(parents[i]).union(*(rows[x]['ancestors'] for x in parents[i]))
    return rows,index,edges,order

tech12_rows,dt12_index,dt12_edges,dt12_order=dt12_catalog()
tech12_targets=['tech_'+k for k in ('basic_science_lab_3','global_research_initiative','science_nexus',
    'global_production_strategy','advanced_metallurgy_2','gateway_construction','titans','juggernaut',
    'mega_shipyard','strategic_coordination','arc_emitter_2','energy_lance_2','mass_accelerator_2','strike_craft_3')]
dt12_use=set().union(*({dt12_index[k]}|tech12_rows[dt12_index[k]]['ancestors'] for k in tech12_targets))

def tech12_numeric():
    """Numeric snapshot only. Node IDs are zero-based. OR group IDs restart per child."""
    return dict(nodes=[(subjects09.index(r['area']),r['cost'],r['tier'],r['weight'],r['flags']) for r in tech12_rows],
                edges=list(dt12_edges),order=list(dt12_order),targets=[dt12_index[k] for k in tech12_targets])

tech12_stats=dict(nodes=len(tech12_rows),edges=len(dt12_edges),or_nodes=sum(bool(r['anypre']) for r in tech12_rows),
    or_groups=sum(len(r['anypre']) for r in tech12_rows),depth=max(r['depth'] for r in tech12_rows),
    zero=sum(bool(r['flags']&4) for r in tech12_rows),conditional=sum(r['conditional_zero'] for r in tech12_rows),
    no_cost=sum(r['cost']<0 for r in tech12_rows),no_weight=sum(r['weight']<0 for r in tech12_rows),
    targets=len(tech12_targets),live=len(dt12_use))

def dt12_gate(i):
    gate=tech12_rows[i]['gate']
    gate={'host_has_dlc = "Federations"':'has_federations_dlc = yes','host_has_dlc = "Apocalypse"':'has_apocalypse_dlc = yes'}.get(gate,gate)
    assert not gate or re.fullmatch(r'(?:(?:is_wilderness_empire|is_nomadic|country_uses_bio_ships|has_megacorp_dlc|has_federations_dlc|has_apocalypse_dlc) = (?:yes|no) *)+',gate),gate
    return gate

def tech12_calc(use_selection=False):
    """Read-only summary. The menu consumes a single-use explicit target request on entry."""
    steps=[mathv('dt'+k,0) for k in ('goal','want','next','num','can','base','unknown','blocked','depth','score','warn','reason','done','atwar')]
    steps.extend(mathv('dtn'+str(i),0) for i in sorted(dt12_use))
    if use_selection:
        steps.append(Cond('is_variable_set = ssw_dt12_once',block([
            mathv('dtwant','ssw_dt12_once'),'clear_variable = ssw_dt12_once'])))
    steps.extend([Cond('is_at_war = yes',mathv('dtatwar',1)),
        Cond('is_variable_set = ssw_plan_mode',Cond('check_variable = { which = ssw_plan_mode value = 2 }',mathv('dtatwar',1)))])
    def select(n):
        k=tech12_targets[n-1]
        i=dt12_index[k]
        return Cond(check('dtgoal','=',0)+' '+dt12_gate(i)+' NOT = { has_technology = '+k+' }',mathv('dtgoal',n))
    for n,k in enumerate(tech12_targets,1):
        steps.append(Cond(check('dtwant','=',n)+' '+dt12_gate(dt12_index[k]),mathv('dtgoal',n)))
    steps.append(Cond(check('dtatwar','=',1),block([select(n) for n in (9,8,7,10,5,4,11)])))
    steps.extend(select(n) for n in (1,2,3,4,5,6,9,10,8,7,11,12,13,14))
    for n,k in enumerate(tech12_targets,1):
        steps.append(Cond(check('dtgoal','=',n),Cond('has_technology = '+k,mathv('dtdone',1),mathv('dtn'+str(dt12_index[k]),1))))
    # The first three conditions are explicit zero-factor clauses in the local weights.
    # Gateway discovery also has a zero factor but cannot be observed by the simulator.
    gates={'tech_alloys_1':'OR = { has_technology = tech_mine_volatile_motes has_technology = tech_volatile_motes has_country_flag = has_market_access }',
           'tech_basic_science_lab_2':'OR = { has_technology = tech_mine_exotic_gases has_technology = tech_exotic_gases has_country_flag = has_market_access }',
           'tech_global_production_strategy':'OR = { has_technology = tech_luxuries_1 country_uses_consumer_goods = no }'}
    assert {tech12_rows[i]['key'] for i in dt12_use if tech12_rows[i]['conditional_zero']}==set(gates)|{'tech_gateway_activation'}
    def need(k):
        name='dtn'+str(dt12_index[k])
        return Cond(check(name,'<','sst_dtmore'),mathv(name,'sst_dtmore'))
    for i in reversed(dt12_order):
        if i not in dt12_use:continue
        t=tech12_rows[i]
        k=t['key']
        node='dtn'+str(i)
        work=[inc('dtnum',1),inc('dtbase',int(t['cost'])) if t['cost']>=0 else inc('dtunknown',1),
              Cond(check(node,'>','sst_dtdepth'),mathv('dtdepth','sst_'+node)),mathv('dtmore','sst_'+node,('+',1))]
        ready=[]
        for p in t['pre']:
            ready.append('has_technology = '+p)
            work.append(Cond('NOT = { has_technology = '+p+' }',need(p)))
        for group in t['anypre']:
            a,b=group
            ga,gb=[dt12_gate(dt12_index[p]) for p in group]
            assert ga.split(' = ')[0]==gb.split(' = ')[0] and {ga.split(' = ')[1],gb.split(' = ')[1]}=={'yes','no'}
            ready.append('OR = { has_technology = '+a+' has_technology = '+b+' }')
            work.append(Cond('NOR = { has_technology = '+a+' has_technology = '+b+' }',Cond(ga,need(a),need(b))))
        # Deeper missing prerequisites first, then lower base cost and stable catalog order.
        better='OR = { '+check(node,'>','sst_dtscore')+' AND = { '+check(node,'=','sst_dtscore')+' '+check('dtprice','>',int(t['cost']))+' } }'
        admit=[inc('dtcan',1),Cond(better,block([mathv('dtnext',i+1),mathv('dtscore','sst_'+node),mathv('dtprice',int(t['cost']))]))]
        eligible=' '.join((dt12_gate(i),'can_research_technology = '+k,gates.get(k,'')))
        if t['conditional_zero']:
            zero_test='NOT = { '+gates[k]+' }' if k in gates else 'NOT = { can_research_technology = '+k+' }'
            code=list(gates).index(k)+1 if k in gates else 4
            work.append(Cond(' '.join(ready)+' '+zero_test,block([inc('dtwarn',1),mathv('dtreason',code)])))
        work.append(Cond(' '.join(ready) or 'always = yes',Cond(eligible,block(admit),inc('dtblocked',1))))
        steps.append(Cond(check(node,'>',0)+' NOT = { has_technology = '+k+' }',block(work)))
    # Initialize the tie-break price before the first comparison.
    return [mathv('dtprice',0)]+steps

def dt12_pages():
    home=B(801,'sst_advanced_home')
    buttons=[nav(821,'深层科技前置','Deep prerequisites'),nav(822,'研究与产业目标','Research and industry'),
             nav(823,'舰队与武器目标','Fleet and weapons'),nav(824,'目录与限制','Catalog and limits')]
    desc=[(check('dtgoal','=',0),'当前可识别的适用目标均已掌握。','No unowned applicable goal among reviewed targets.')]
    zh='\\n缺 [Root.sst_dtnum] 项，含目标。最长缺 [Root.sst_dtdepth] 层，基础费用共 [Root.sst_dtbase]。\\n可研 [Root.sst_dtcan] 项，前置齐但受限 [Root.sst_dtblocked] 项。\\n'
    en='\\nMissing [Root.sst_dtnum] including goal, [Root.sst_dtdepth] layers, base cost [Root.sst_dtbase].\\nEligible [Root.sst_dtcan], gated despite prerequisites [Root.sst_dtblocked].\\n'
    for n,key in enumerate(tech12_targets,1):
        i=dt12_index[key]
        title='§Y$'+key+'$§!'
        cond=check('dtgoal','=',n)+' '
        desc.append((cond+check('dtdone','=',1),title+' 已掌握。请选择其他目标。',title+' already researched. Choose another goal.'))
        blocked=[('尚无可研起点。请核对层级、资源、探索或特殊解锁。','No eligible starting point. Check tiers, resources, discovery and special unlocks.'),
            ('合金科技抽取权重为零。先解锁易爆微粒开采、制造或市场准入。','Alloy tech has zero draw weight. Unlock mote extraction, production or market access.'),
            ('研究设施抽取权重为零。先解锁异星天然气开采、制造或市场准入。','Lab tech has zero draw weight. Unlock exotic gas extraction, production or market access.'),
            ('本局使用消费品。先核对 $tech_luxuries_1$，缺少时该项抽取权重为零。','This empire uses consumer goods. Missing $tech_luxuries_1$ sets draw weight to zero.'),
            ('星门激活尚不可研。检查层级、是否发现星门或 L 星门、已联络国家是否掌握激活科技。','Gateway activation is unavailable. Check tier, gateway or L-gate discovery, or contacts with activation tech.')]
        for reason,(zc,ec) in enumerate(blocked):
            desc.append((cond+check('dtdone','=',0)+' '+check('dtnext','=',0)+' '+check('dtreason','=',reason),title+zh+zc,title+en+ec))
        for p in sorted(tech12_rows[i]['ancestors']|{i}):
            r=tech12_rows[p]
            nxt='§G$'+r['key']+'$§!'
            hint='\\n星门激活另看已发现通道或已知国家的科技。' if r['key']=='tech_gateway_activation' else ''
            hint_en='\\nGateway activation also depends on discovery or contacts.' if hint else ''
            desc.append((cond+check('dtnext','=',p+1),title+zh+'先找 '+nxt+'，基础费用 [Root.sst_dtprice]。'+hint+'\\n仅在卡面出现时选。优先解最长前置链，同层取基础费用低者。完成后重算。',
                title+en+'Look for '+nxt+', base cost [Root.sst_dtprice].'+hint_en+'\\nPick only if offered. Longest chain first, lower cost breaks ties. Recalculate after each step.'))
    cpage(821,'深层科技 · 先解哪项','Deep research priorities',desc,tech12_calc(True),buttons[1:]+[B(721,'sst_nav_721'),home,close])
    for page,indices,zh,en in [(822,(1,2,3,4,5,6,9),'研究与产业目标','Research and industry'),
            (823,(7,8,10,11,12,13,14),'舰队与武器目标','Fleet and weapons')]:
        opts=[]
        for n in indices:
            k=tech12_targets[n-1]
            opts.append(B(821,L('sst_dt12_pick_'+str(n),'$'+k+'$'),'set_variable = { which = ssw_dt12_once value = '+str(n)+' }',dt12_gate(dt12_index[k])))
        cpage(page,zh,en,('选择目标后按本局已知科技追溯前置。选项按路线和内容包筛选，不会启动研究。\\n研究站和船坞等巨构还需另行建造。已持有的分支不会重复计算。',
            'Choose a target to trace missing prerequisites. Options respect country and DLC gates. This never starts research. Megastructures still need construction. Known branches are skipped.'),[],
            opts+[buttons[0],buttons[823-page+1],home,close])
    s=tech12_stats
    cpage(824,'科技目录 · 推演边界','Technology catalog limits',(
        f"原版 {s['nodes']} 项，{s['edges']} 条前置关系。{s['or_nodes']} 项含 {s['or_groups']} 组任选前置，最长 {s['depth']} 层。\\n游戏内追踪 {s['targets']} 个目标，连同可能前置共 {s['live']} 项。\\n{s['zero']} 项基础或固定权重为零，{s['conditional']} 项含条件归零，{s['no_cost']} 项无固定费用。\\n按原型基费相加，忽略规模、变体及已有进度。研究中心和合金技术需留意气体、微粒或市场准入。未读取抽卡、事件和探索进度。",
        f"{s['nodes']} base definitions, {s['edges']} edges. {s['or_nodes']} have {s['or_groups']} alternative groups. Depth up to {s['depth']}.\\n{s['targets']} live targets cover {s['live']} nodes.\\n{s['zero']} zero base or fixed weights, {s['conditional']} conditional zeros, {s['no_cost']} without flat costs.\\nBase costs exclude size, swaps and progress. Check gas, motes or market access for labs and alloys. Cards, events and exploration are unknown."),[],
        buttons[:3]+[home,close])
dt12_pages()

