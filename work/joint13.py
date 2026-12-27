"""Immediate deficits first. Compare one marginal investment after the same reserved package."""
long13=B(901,L('sst_long_home','长期推演 · 下一项投资','Next investment'))
def joint13_rank():
    steps=[mathv('lgselect',0),mathv('lgscore',0),mathv('lgmove',0),mathv('lggap','sst_jbalance_alloys',('*',-1)),low('lggap'),
        mathv('lgearly',0),mathv('lgmeal','sst_plan_price_minerals'),Cond('is_catalytic_empire = yes',mathv('lgmeal','sst_plan_price_food')),
        Cond(p10gt('jwar'),block([mathv('lgearly','sst_jflalloys',('-','sst_jearlya')),Cond(p10gt('jmega'),inc('lgearly','sst_mgalloys')),low('lgearly')])),
        mathv('lgneed','sst_lggap'),Cond(check('lgearly','>','sst_lgneed'),mathv('lgneed','sst_lgearly')),
        mathv('lgremain','sst_lgneed'),mathv('lgmvleft','sst_lgneed'),mathv('lgbdleft','sst_lgneed'),
        mathv('lgmr','sst_jhalf',('-','sst_mvdelay'),('*','sst_py')),low('lgmr'),
        Cond(p10gt('mvok'),block([
            mathv('lgmove','sst_mvgain',('*','sst_plan_price_alloys'),('-','sst_mvu')),
            mathv('lgfee','sst_mve',('*','sst_plan_price_energy')),sub('lgmove','sst_lgfee'),
            mathv('lginputs','sst_mvfeed',('*','sst_lgmeal')),sub('lgmove','sst_lginputs')]))]
    for ix,v,eligible,cash,full,mid in [(1,'lgmvleft',p10gt('mvok'),'lgmove','mvgain','lgmr'),
                                           (2,'lgbdleft',p10gt('bdbest'),'bdvalue','bdalloys','bdearly')]:
        pick=[mathv(v,'sst_lggap',('-','sst_'+full)),low(v),mathv('lgpeak','sst_lgearly',('-','sst_'+mid)),
              Cond(check('lgpeak','>','sst_'+v),mathv(v,'sst_lgpeak'))]
        better=p10or(check(v,'<','sst_lgremain'),check(v,'=','sst_lgremain')+' '+check(cash,'>','sst_lgscore'))
        # A non-alloy project cannot supersede a known wartime shortfall.
        pick.append(Cond(p10or(p10eq('lgneed',0),check(v,'<','sst_lgneed'))+' '+better,
            block([mathv('lgselect',ix),mathv('lgscore','sst_'+cash),mathv('lgremain','sst_'+v)])))
        steps.append(Cond(eligible,block(pick)))
    # The colony is a counterfactual, never a free additional order.
    steps.extend([mathv('lgexpand',0),
        Cond(p10eq('xpflag',6)+' '+p10eq('lgneed',0)+' '+p10eq('xpvirtual',0)+' '+check('xpsurplus','>','sst_lgscore'),
             mathv('lgexpand',1)),
        mathv('lgrisk',-1),mathv('lgdiff',-1),
        Cond(p10gt('drsvalid'),block([mathv('lgdiff','sst_drshi',('-','sst_drslo')),
            mathv('lgrisk','sst_rtgain',('*','sst_drsprob'),('/',100))])),
        mathv('lgact',0)])
    cases=[
        (1,p10or(p10eq('origin',0),p10gt('warx'),p10gt('dpurgent'))),
        (2,p10gt('lgneed')+' '+p10eq('lgselect',1)),
        (3,p10gt('lgneed')+' '+p10eq('lgselect',2)),
        (4,p10or(p10gt('pissues'),p10gt('lgneed'))),
        (5,p10gt('jfront')),
        (6,p10mode(1)+' '+p10gt('bdlabbest')),
        (7,p10gt('lgexpand')+' '+p10eq('jmil',0)+' '+p10eq('plan_mode',0)),
        (2,p10eq('lgselect',1)),(3,p10eq('lgselect',2)),
        (8,p10gt('rtfirst')+' '+p10gt('drsvalid')),
        (9,p10gt('rtfirst')),(10,p10gt('dtnext')),
        (11,p10gt('xpvirtual')),(12,'always = yes')]
    for i,when in cases:steps.append(Cond(p10eq('lgact',0)+' '+when,mathv('lgact',i)))
    return steps

def combined13():
    return jsteps+tech12_calc()+draw13_calc()+move13_calc()+build13_calc()+growth13_calc()+joint13_rank()
long13_steps=combined13()
long13_actions=[
 ('先处理未计价损失、影响力或战争假设。','Resolve unpriced losses, influence or war assumptions.',701),
 ('先核对跨星补冶金。迁入 100 人后，期末和战时中点的较大合金缺口为 [Root.sst_lgremain]。','Check moving 100 workers into forge jobs. Remaining peak alloy gap [Root.sst_lgremain].',911),
 ('先看施工顺序。第 [Root.sst_bdfirst] 月末首次完工，窗口内新增合金 [Root.sst_bdalloys]，剩余较大缺口 [Root.sst_lgremain]。','Check construction. First completion month [Root.sst_bdfirst]. Extra alloys [Root.sst_bdalloys]. Residual gap [Root.sst_lgremain].',931),
 ('先保供。试算仍有缺口，检查月单和未满足的岗位。','Cover remaining deficits first. Review orders and idle posts.',704),
 ('前期连败吃紧。先检查船坞、积压和周转资金。','Early losses strain supplies. Review yards and working capital.',802),
 ('科研目标下先核对实验室。完工后到期末约增加 [Root.sst_bdlabpoints] 点基础科研。','Research focus. Check lab space for ~[Root.sst_bdlabpoints] added base research.',932),
 ('优先勘察殖民目标。若新星月净产相当于 12 能量，账面收益领先。先核对实际产出与规模门槛。','Survey first. At 12 net energy equivalent/mo expansion leads on cash. Verify actual output and size.',941),
 ('先看三系科技顺序。再用抽卡区间判断是否准备备选。','Review research queues and draw ranges before choosing a backup.',951),
 ('首选路线有候选，权重不足以估算。核对卡面和三系备选。','A route exists without a reliable weight estimate. Check parallel queues.',951),
 ('短线没有合适选择。优先查看深层科技的可研起点。','No short route. Check deep prerequisites.',821),
 ('虚拟簇集扩张可能压低原有岗位产出。先验算科研门槛。','Virtual clustering can slow existing jobs. Check thresholds.',942),
 ('没有额外投资通过筛选。保留原计划，核对局势后重算。','No extra investment clears the filters. Keep the current plan.',701)]
def long13_pages():
    links=[B(i,'sst_nav_'+str(i)) for i in (951,921,911,931,941)]
    see=nav(902,'为什么这样排？','Compare outcomes')
    title=L('sst_lgnext','查看这一步','Review this move')
    d=[];opts=[]
    for i,(z,e,dest) in enumerate(long13_actions,1):
        g=p10eq('lgact',i)
        d.append((g,'§Y下一项§!　'+z+'\\n\\n原预算已扣增援、巨构与法令中的入选项。只试加一项，避免重复用工。\\n可核对迁移 [Root.sst_mvpair]，施工可选 [Root.sst_bdcount] 组，科研短线 [Root.sst_rtcount] 条。\\n\\n先保供，再按目标比较。施工或迁移后重开，实际操作由你确认。',
          '§YNext investment§!  '+e+'\\n\\nBudget after selected fleet, project and edicts. One extra action at a time. Migration pair [Root.sst_mvpair], build choices [Root.sst_bdcount], short routes [Root.sst_rtcount].\\nRefresh after acting. Manual confirmation.'))
        opts.append(B(dest,title,when=g))
    work=long13_steps+[rd(k,2) for k in ('lgremain','lgmove','bdvalue','lgscore','bdlabpoints','bdalloys','lgneed','xpsurplus','lgrisk','lgdiff')]
    cpage(901,'长期推演 · 下一项投资','Next investment',d,work,opts+[see,B(1001,'sst_nav_1001')]+links+[home11,p10set,close])
    summary=[]
    for xp in [False,True]:
        for mv in [False,True]:
            cond=(p10eq('xpflag',6) if xp else 'NOT = { '+p10eq('xpflag',6)+' }')+' '+p10eq('mvok',int(mv))
            a='[Root.sst_lgmove]' if mv else '—'
            b='[Root.sst_xpsurplus]' if xp else '—'
            summary.append((cond,'合金缺口 [Root.sst_lgneed]，取期末和战时中点的较大值。\\n期内净收益，单位为贸易等值\\n迁移 '+a+'　施工 [Root.sst_bdvalue]　殖民假设 '+b+'\\n迁移的 1 凝聚力按 1 贸易，施工 0 表示未入选。殖民按境内月净增 12 能量，规模代价另查。\\n\\n先比合金缺口，再比净收益。科研目标可优先实验室。首步抽取率区间宽 [Root.sst_lgdiff] 个百分点，提速收益乘首轮估值约 [Root.sst_lgrisk] 点。−1 未知。后续假设能抽到。',
                'Peak alloy gap [Root.sst_lgneed] at end or wartime midpoint. Net trade equivalent\\nMove '+a+'   Build [Root.sst_bdvalue]   Colony scenario '+b+'\\nUnity at 1 trade, build 0 = none, colony at 12 net energy/mo. Size separate.\\nPrefer smaller gaps then higher returns. Science may prefer labs. First draw range width [Root.sst_lgdiff] pp. Speed gain × first draw estimate ~[Root.sst_lgrisk] points, −1 unknown. Later cards assumed.'))
    cpage(902,'联合排序依据','Ranking assumptions',summary,work,links+[long13,home11,close])
long13_pages()
