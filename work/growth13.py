"""A conditional ordinary colony within owned space. The target and route are not assumed discovered."""
def growth13_costs():
    # 00_ship_sizes colonizer. Each trigger is additive. Do not overwrite the
    # food or energy costs paid by another branch (bio, synth, infernal).
    w=[mathv('xpal',200),Cond('is_virtual_empire = yes',mathv('xpal',100)),
       mathv('xpcg',0),Cond('is_gestalt = no',mathv('xpcg','sst_xpal')),
       mathv('xpen',0),mathv('xpmi',0),mathv('xpfo',0),mathv('xpbase',200),
       Cond('is_hive_empire = yes',mathv('xpbase',500))]
    normal='is_robot_empire = no '+p10or('is_hive_empire = yes','NOT = { has_origin = origin_synthetic_fertility }')
    w.extend([Cond(normal+' is_lithoid_empire = no is_infernal_empire = no',inc('xpfo','sst_xpbase')),
        Cond(normal+' is_lithoid_empire = yes',inc('xpmi','sst_xpbase')),
        Cond('country_uses_bio_ships = yes',block([mathv('xpshift','sst_xpal',('*',1.75)),inc('xpfo','sst_xpshift'),
             mathv('xpal','sst_xpal',('*',.5))])),
        Cond('is_robot_empire = yes',block([inc('xpen',200),Cond('is_gestalt = yes',inc('xpen',300)),
             Cond('is_virtual_empire = yes',inc('xpen',200))])),
        Cond('has_origin = origin_synthetic_fertility',inc('xpen',200)),
        Cond('is_infernal_empire = yes',block([inc('xpal',100),Cond('is_hive_empire = yes',inc('xpen',400))])),
        mathv('xproute',0),Cond('is_nomadic = no is_guided_sapience_empire = no is_wilderness_empire = no '
             'has_technology = tech_colonization_1 OR = { '+' '.join('has_technology = tech_'+k for k in
             ('hyper_drive_1','hyper_drive_2','hyper_drive_3','jump_drive_1','psi_jump_drive_1'))+' }',mathv('xproute',1))])
    # 360 base yard days, 6 hypothetical months of transit, 34 months at
    # 3 growth/mo to reach 100; reserve 8 energy/mo plus 1 in transit.
    w.extend([mathv('xpship',0),mathv('xpready',0),mathv('xptravel',6),mathv('xpdev',34),
        mathv('xpgrowth',1,('+','modifier:planet_colony_development_speed_mult')),
        Cond(p10gt('xpgrowth'),block([mathv('xpdev',100,('/','sst_xpgrowth'),('/',3)),ceil('xpdev'),low('xpdev',1)]),mathv('xproute',0)),
        mathv('xpfree','sst_effective',('-','sst_ward'),('-','sst_ward')),
        Cond(p10gt('xpfree')+' '+p10gt('factor'),block([
            mathv('xpship',12,('/','sst_factor')),ceil('xpship'),mathv('xpwork',1080,('/','sst_xpfree')),ceil('xpwork'),
            Cond(check('xpwork','>','sst_xpship'),mathv('xpship','sst_xpwork')),
            mathv('xpready','sst_xpship',('+','sst_jfleta'),('+','sst_xptravel'))])),
        mathv('xpstart','sst_xpready',('+','sst_xpdev')),mathv('xpmaint','sst_xpdev',('*',8),('+','sst_xptravel')),
        mathv('xppaid','sst_xpen',('+','sst_xpmaint')),
        mathv('xpcost',0),mathv('xpafford',1)])
    for key,r in [('al','alloys'),('fo','food'),('mi','minerals'),('cg','consumer_goods'),('paid','energy')]:
        col='sst_xp'+key
        liquid='xpb'+key
        w.append(mathv(liquid,'value:sst_stock_'+r))
        if r in ['alloys','food']:
            w.extend([sub(liquid,'sst_jfl'+r),Cond(p10gt('jmega'),sub(liquid,'sst_mg'+r)),
                      mathv('xphalf','sst_jearly'+('a' if r=='alloys' else 'f'),('-','sst_jfl'+r)),
                      Cond(p10gt('jmega'),sub('xphalf','sst_mg'+r)),
                      Cond(p10gt('jwar'),_wlcap(liquid,'xphalf')),_wlcap(liquid,'jbalance_'+r)])
        else:w.append(_wlcap(liquid,'end_'+r))
        w.extend([Cond(check(liquid,'<',col),mathv('xpafford',0)),mathv('xpprice',col,('*','sst_plan_price_'+r)),inc('xpcost','sst_xpprice')])
    return w

def growth13_calc():
    w=growth13_costs()
    w.extend([mathv('xppop',1,('+','modifier:empire_size_pops_mult')),low('xppop'),
        mathv('xpdelta','sst_xppop',('*',.5),('*','sst_mul'),('+','sst_add')),
        mathv('xpexcess','sst_size',('+','sst_xpdelta'),('-',100)),low('xpexcess'),
        sub('xpexcess','sst_taxable'),mathv('xppen','sst_xpexcess',('*',.002),('*','sst_impact')),
        mathv('xpvirtual',0),mathv('xpvratio',1),mathv('xpvalid',1),
        Cond('has_tradition = tr_virtuality_1',block([
           mathv('xpvirtual',1),mathv('xpunits','trigger:num_owned_planets',('*',-10),('+',175)),
           Cond(check('xpunits','>',10),mathv('xpvratio','sst_xpunits',('-',10),('/','sst_xpunits')),mathv('xpvalid',0))])),
        mathv('xpsci','sst_ttflow0',('+','sst_ttflow1'),('+','sst_ttflow2')),
        mathv('xpunity','value:sst_flow_unity'),Cond(p10gt('jed'),sub('xpunity','sst_bill')),low('xpunity')])
    for a,m,raw in [('r','tech','xpsci'),('u','trad','xpunity')]:
        w.extend([mathv('xp'+a+'rate','sst_xppen',('*','sst_'+m),('/','sst_'+m+'mul'),('+',1),('-','sst_xpvratio')),
                  mathv('xp'+a+'steady','sst_xp'+a+'rate',('*','sst_'+raw))])
    # Stress-test positive NET output equivalent to 6 / 12 / 24 energy a month.
    # No revenue, technology, migrants or queue slots flow back into the treasury.
    w.extend([mathv('xpunit','sst_plan_price_energy',('*',12)),
        mathv('xppayback',-1),Cond(p10gt('xpready'),block([mathv('xppayback','sst_xpcost',('/','sst_xpunit')),ceil('xppayback'),inc('xppayback','sst_xpstart')])),
        mathv('xpsurplus',0),mathv('xpactive',0),mathv('xpcut',-1),mathv('xprneed',-1),mathv('xpuneed',-1)])
    for h in (60,120,240):
        suf=str(h)
        w.extend([mathv('xpmonths'+suf,h,('-','sst_xpstart')),low('xpmonths'+suf),
             mathv('xpnet'+suf,'sst_xpmonths'+suf,('*','sst_xpunit'),('-','sst_xpcost')),
             Cond(p10eq('plan_months',h),block([mathv('xpactive','sst_xpmonths'+suf),mathv('xpsurplus','sst_xpnet'+suf)]))])
    w.extend([mathv('xplow','sst_xpactive',('*','sst_xpunit'),('/',2),('-','sst_xpcost')),
              mathv('xphigh','sst_xpactive',('*','sst_xpunit'),('*',2),('-','sst_xpcost')),
              Cond(p10gt('xpactive')+' '+p10gt('xpready')+' '+p10gt('xpvalid'),block([
                  mathv('xpcut','sst_xpcost',('/','sst_xpactive')),
                  mathv('xptaxspan','sst_xpactive',('+','sst_xpdev'),('/','sst_xpactive')),
                  mathv('xprneed','sst_xprsteady',('*','sst_xptaxspan')),
                  mathv('xpuneed','sst_xpusteady',('*','sst_xptaxspan'))])),
              mathv('xpflag',0)])
    for i,gate in [(1,p10eq('xproute',0)),(2,p10or(p10eq('xpready',0),p10gt('jfront'),p10gt('warx'))),
              (3,p10or(p10eq('xpafford',0),p10gt('pissues'))),(4,p10or(p10eq('xpvalid',0),p10eq('xpactive',0))),
              (5,check('xpsurplus','<=',0)),(6,'always = yes')]:
        w.append(Cond(p10eq('xpflag',0)+' '+gate,mathv('xpflag',i)))
    return w

def growth13_pages():
    steps=jsteps+growth13_calc()
    links=[nav(941,'殖民值不值？','Colony payback'),nav(942,'新殖民地的科研与传统门槛','Size and output'),
           nav(943,'殖民船与开工预算','Colony ship budget'),B(505,'sst_nav_505'),B(901,'sst_long_home'),close]
    notes=[('当前路线不适用普通殖民船或缺科技。','Ordinary hull unavailable or technology missing.'),
        ('战损或船坞受限，暂缓。','Losses or yards unresolved.'),
        ('组合后的资源不足。','Insufficient funds after reservations.'),
        ('期限太短或虚拟劳动力无法估算。','Window too short or virtual workforce unknown.'),
        ('基准情景无法在期限内赚回投入。','Base scenario does not recover cost in time.'),
        ('基准情景回本，仍须核对新星的实际净产和规模代价。','Base scenario pays back. Check actual surplus and size effects.')]
    display=steps+[rd('xp'+v,2) for v in ['delta','surplus','cut','cost','rneed','uneed','rsteady','usteady','net60','net120','net240','low','high']]
    ok=p10gt('xproute')+' '+p10gt('xpready')
    none='NOT = { '+ok+' }'
    rows=[]
    for i,(cn,en) in enumerate(notes,1):
        body='\\n假设境内有合法目标，投产后每月净赚 12 能量等值。\\n从现在第 [Root.sst_xpstart] 月末起计收入，约第 [Root.sst_xppayback] 月收回成本。\\n60 / 120 / 240 月净额\\n[Root.sst_xpnet60] / [Root.sst_xpnet120] / [Root.sst_xpnet240]\\n当前期限改按 6 或 24 的净额 [Root.sst_xplow] / [Root.sst_xphigh]。\\n均为贸易等值，未计后续投资及科研损失。'
        engl='\\nAssumes a legal site in owned space and net 12 energy equivalent/mo. Income after month [Root.sst_xpstart], payback month [Root.sst_xppayback].\\nNet trade after 60 / 120 / 240 months\\n[Root.sst_xpnet60] / [Root.sst_xpnet120] / [Root.sst_xpnet240].\\nAt 6 or 24 over selected horizon [Root.sst_xplow] / [Root.sst_xphigh]. No further investment or science losses priced.'
        rows.append((p10eq('xpflag',i),cn+(body if i>=3 else '请看造价和规模门槛。'),en+(engl if i>=3 else ' Review prices and size.')))
    cpage(941,'扩张 · 多久回本？','Colony payback',rows,display,links[1:])
    cpage(942,'扩张 · 维持发展速度','Expansion thresholds',[
        (ok+' '+p10gt('xpvalid')+' '+p10gt('xpactive'),
         '殖民地与 100 新人口约增 [Root.sst_xpdelta] 规模。\\n投产后稳态每月需多 [Root.sst_xprsteady] 总科研和 [Root.sst_xpusteady] 凝聚力。若从登陆起就计规模，为在期限内追平，需 [Root.sst_xprneed] / [Root.sst_xpuneed]。财务持平需每月净增 [Root.sst_xpcut] 贸易等值。\\n按现有三系比例。虚拟簇集按全数字岗位压力测试。未计新区划与后续人口。',
         'Colony + 100 pops add ~[Root.sst_xpdelta] size. Steady extra science / unity needed per month [Root.sst_xprsteady] / [Root.sst_xpusteady]. To catch up within horizon if size applies at landing [Root.sst_xprneed] / [Root.sst_xpuneed]. Cash threshold [Root.sst_xpcut] trade equivalent/mo. Same science mix. Virtual clustering assumes digital jobs. No new districts or later growth.'),
        (p10or(none,p10eq('xpvalid',0),p10eq('xpactive',0)),
         '不能确认期限内投产，或路线特殊。仅供对照，普通新增一星与 100 人约增加 [Root.sst_xpdelta] 规模。请另核对虚拟、游牧及特殊殖民规则。',
         'No confirmed active window. Ordinary colony plus 100 pops adds ~[Root.sst_xpdelta] size. Check virtual, nomad and special rules.')],
         display,[links[0]]+links[2:])
    cpage(943,'普通殖民船 · 预算','Ordinary colony ship',[
        (p10eq('xproute',0),'无普通殖民船路径。检查殖民科技、超光速或特殊殖民方式。','No ordinary path. Check colony tech, FTL and special colonization.'),
        (p10gt('xproute'),'基础费用　合金 [Root.sst_xpal]，食物 [Root.sst_xpfo]，矿物 [Root.sst_xpmi]，消费品 [Root.sst_xpcg]，能量 [Root.sst_xpen]。\\n预留 [Root.sst_xpmaint] 能量，含假设航行 6 月、发展 [Root.sst_xpdev] 月。连同预留共 [Root.sst_xpcost] 贸易等值。\\n360 船坞日，先让已选增援建造。预算通过为 1　[Root.sst_xpafford]。战损、吞吐及合法目标另核。未计特价船、距离变化或折扣。',
         'Base cost [Root.sst_xpal] alloys, [Root.sst_xpfo] food, [Root.sst_xpmi] minerals, [Root.sst_xpcg] goods, [Root.sst_xpen] energy. Reserve [Root.sst_xpmaint] energy for assumed 6 months travel and [Root.sst_xpdev] months development. Total [Root.sst_xpcost] trade equivalent. 360 yard-days after planned fleet. Budget pass = 1 [Root.sst_xpafford]. Confirm losses, capacity and site. No price modifiers.')],
        display,[links[0],links[1],p10yard,links[4],close])
growth13_pages()
