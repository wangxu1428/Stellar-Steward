"""Choose an affordable portfolio, not a sum of independent headlines."""
_jresources=('alloys','food','rare_crystals','unity','trade')
def package11_steps(reselect=False):
    # Mask bits: edicts=1, reinforcement=2, investment=4.
    w=[mathv('jpack',0),mathv('jfits',0),mathv('jmaxrank',0),mathv('jmil',0),
       Cond(p10or(p10gt('jwar'),p10mode(2)),mathv('jmil',1)),
       mathv('jfront',0),Cond(p10gt('jwar')+' '+p10or(p10gt('jexposed'),check('jburstdays','<',0)),mathv('jfront',1))]
    for k in _jresources:
        w.extend([mathv('jstart_'+k,'value:sst_stock_'+k),mathv('jbalance_'+k,'sst_end_'+k)])
    w.extend([mathv('jtechlink',0),mathv('jbenefit',0)])
    # The nearest blocked ship is only a diagnostic. Never assume the
    # technology exists before the player actually researches it.
    for i,ids in fleet11_req.items():
        for k,row in enumerate(tech11_rows,1):
            if row['key'] in ids:
                w.append(Cond(p10eq('flnear',i)+' '+p10eq('fltech',1)+' '+p10eq('rtfirst',k),mathv('jtechlink',1)))
    for mask in range(1,8):
        prefix=_f12p(mask) if reselect and mask&2 else 'fl'
        gate=[p10eq('pissues',0),p10eq('warx',0),p10gt('origin')]
        if mask&1:gate.extend([p10gt('pickset'),check('overhead','<=','sst_jbudget')])
        if mask&2:gate.extend([p10gt(prefix+'best'),p10eq('jfront',0)])
        if mask&4:gate.extend([p10gt('mgbest'),p10gt('mgvalue'),p10eq('jfront',0)])
        trial=[];ok=[];pay=[]
        for k in _jresources:
            costs=[]
            if mask&1 and k=='unity':costs.append('sst_paid')
            if mask&2 and k in _flresources:costs.append('sst_'+prefix+('crystals' if k=='rare_crystals' else k))
            if mask&4 and k in ('alloys','food','unity'):costs.append('sst_mg'+k)
            trial.extend([mathv('jbill',0,*[('+',v) for v in costs]),mathv('jcash_'+k,'sst_jstart_'+k,('-','sst_jbill')),
                          mathv('jafter_'+k,'sst_end_'+k,('-','sst_jbill'))])
            if mask&1 and k in ('unity','trade'):
                trial.extend([mathv('jmonthly','sst_bill' if k=='unity' else 'sst_overhead',('*','sst_plan_months')),sub('jafter_'+k,'sst_jmonthly')])
            ok.extend([check('jcash_'+k,'>=',0),check('jafter_'+k,'>=',0)])
            if k in ('alloys','food','rare_crystals'):
                match={'alloys':'a','food':'f','rare_crystals':'c'}[k]
                trial.append(mathv('jmid_'+k,'sst_jearly'+match,('-','sst_jbill')))
                if mask&6:ok.append(p10or(p10eq('jwar',0),check('jmid_'+k,'>=',0)))
            pay.append(mathv('jbalance_'+k,'sst_jafter_'+k))
        if mask&4:
            ok.append(check('jcash_alloys','>=','sst_mgreserve'))
        # Maximize compatible actions. Tie-breakers are explicitly policy,
        # never a conversion between fleet DPS, science and treasury.
        rank=sum(int(bool(mask&i)) for i in [1,2,4])*8
        trial.extend([mathv('jrank',rank+(mask&1)+(mask&4)+(mask&2)),
          Cond(p10gt('jmil'),mathv('jrank',rank+(mask&1)+(4 if mask&2 else 0)+(2 if mask&4 else 0))),
          Cond(p10mode(1)+' '+p10eq('jmil',0),mathv('jrank',rank+(4 if mask&1 else 0)+(2 if mask&4 else 0)+int(bool(mask&2))))])
        trial.append(Cond(' '.join(ok),block([inc('jfits',1),Cond(check('jrank','>','sst_jmaxrank'),
            block([mathv('jmaxrank','sst_jrank'),mathv('jpack',mask)]+pay))])))
        w.append(Cond(' '.join(gate),block(trial)))
    for bit,key in [(1,'ed'),(2,'ship'),(4,'mega')]:
        w+=[mathv('j'+key,0),Cond(p10or(*[p10eq('jpack',m) for m in range(1,8) if m&bit]),mathv('j'+key,1))]
    if reselect:
        for k in _f12fields:
            w.append(mathv('jfl'+k,0))
        for mask in _f12masks:
            w.append(Cond(p10eq('jpack',mask),block([mathv('jfl'+k,'sst_'+_f12p(mask)+k) for k in _f12fields])))
        w.extend([mathv('jswap',0),Cond(p10gt('jflbest')+' NOT = { '+check('jflbest','=','sst_flbest')+' }',mathv('jswap',1))])
    return w

def joint_decision11():
    order=[
      (1,p10or(p10eq('origin',0),p10gt('warx'))),
      (2,p10gt('dpurgent')),
      (3,p10gt('jmissing')),
      (4,p10gt('pissues')),
      (5,p10gt('short')),
      (6,p10gt('jextra')),
      (7,p10gt('wlworkers')),
      (8,p10gt('jfront')),
      (9,p10gt('jtechlink')+' '+p10gt('jmil')),
      (10,p10gt('jship')+' '+p10gt('jmil')),
      (11,p10mode(3)+' '+p10gt('record')+' '+p10gt('save')),
      (9,p10gt('rtbest')+' '+p10mode(1)),
      (12,p10gt('jmega')),
      (13,p10gt('jed')),
      (9,p10gt('rtbest')),
      (10,p10gt('jship')+' '+p10eq('flauto',0)),
      (14,'always = yes')]
    w=[mathv('jact',0)]
    for idx,gate in order:w.append(Cond(p10eq('jact',0)+' '+gate,mathv('jact',idx)))
    return w
def combined11():
    return joint11_inputs()+tech11_calc()+fleet11_calc()+fleet12_calc()+package11_steps(True)+joint_decision11()
def view11(steps):
    return steps+[rd(k,2) for k in ['jpaid','jmissing','jfrontgap','jbudget','jpeacea','jpeacef','jsteadya','jsteadyf','jearlya','jearlyf','jearlyc','jyard','jburstdays','end_alloys','end_trade']]

home11=B(701,'sst_joint_home')
home12=B(801,L('sst_advanced_home','联合重选 · 科技、军费与船坞','Joint alternatives and timing'))
budget11=nav(702,'同一笔钱能做几件事？','Joint budget')
compare11=nav(703,'和平、常规战损与前期连败','Peace, war and early losses')
flows11=nav(704,'调岗后的物资与月单','Orders after staffing')
ships11=B(711,'sst_nav_711');routes11=B(721,'sst_nav_721');planets11=B(731,'sst_nav_731')
actions11=[
 ('先核对战争情景。有战损尚未计价，暂缓追加投资。','Select a priced replacement scenario before investing.',304),
 ('先检查影响力。按现有条约，下个月可能耗尽。','Review pact fees. Influence may run out next month.',622),
 ('合金仍差 [Root.sst_jmissing]。可配冶金 [Root.sst_wlforge] 组，目标 [Root.sst_pgroups] 组。先补原料、岗位或临时进口。','Alloy shortfall [Root.sst_jmissing]. Staffed [Root.sst_wlforge] of [Root.sst_pgroups] groups. Secure inputs or imports.',704),
 ('按可用人口重算后仍有 [Root.sst_pissues] 项赤字。先查物资表，暂缓增援和巨构。','[Root.sst_pissues] deficits remain after staffing. Check balances before expanding.',704),
 ('补舰每季还差 [Root.sst_short] 船坞日。先看扩建成本和工期，造新舰会挤占补舰队列。','Short [Root.sst_short] yard-days per quarter. Check expansion cost and delay.',605),
 ('冶金不足。建议先核对每月共增购 [Root.sst_jbuy] 合金，其中 [Root.sst_jextra] 用于缺员或战备缺口。','Unstaffed forges. Review [Root.sst_jbuy] extra alloys/mo, including [Root.sst_jextra] to cover missing workers.',704),
 ('先核对 [Root.sst_wlcount] 颗星上的 [Root.sst_wlworkers] 名失业人口。可新增冶金 [Root.sst_wlforge] 组，研究 [Root.sst_wllab] 组。','Check [Root.sst_wlworkers] unemployed on [Root.sst_wlcount] planets. Potential forges [Root.sst_wlforge], labs [Root.sst_wllab].',731),
 ('常规战损付得起，若连败则资源或船坞吃紧。保留库存再投资。','Steady losses covered. Early losses strain supplies or yards. Hold a reserve.',703),
 ('若抽到，优先检查科研首步。整条路线共 [Root.sst_rtlen] 步，约 [Root.sst_rtmonths] 月，提速部分额外约 [Root.sst_rtgain] 科研点。','If offered, review research first. [Root.sst_rtlen] steps in ~[Root.sst_rtmonths] months, speed gain ~[Root.sst_rtgain] points.',721),
 ('优先复核符合敌情的增援。候选可负担 [Root.sst_jflcount] 组，首选 [Root.sst_jflships] 艘，至少 [Root.sst_jfleta] 月。','Review reinforcement. [Root.sst_jflcount] affordable packages. Top pick [Root.sst_jflships] hulls, at least [Root.sst_jfleta] months.',711),
 ('先核实降规模路径。等产出下传统费用可降约 [Root.sst_save]%。','Review size reduction. Tradition costs may fall ~[Root.sst_save]%.',112),
 ('先复核可回本巨构，预计含工期 [Root.sst_mgpayback] 月回本。','Review the positive project. Payback ~[Root.sst_mgpayback] months including construction.',641),
 ('先核对法令组合。每月新增凝聚力开支 [Root.sst_bill]，贸易额 [Root.sst_overhead]。','Review edicts. Added upkeep [Root.sst_bill] unity and [Root.sst_overhead] trade/mo.',609),
 ('目前没有足够依据调整。保留库存，核对其他参谋和扩张门槛。','No immediate change justified. Hold reserves and check expansion.',601)]
jdesc=[];jbutton=[]
for idx,(z,e,target) in enumerate(actions11,1):
    gate=p10eq('jact',idx)
    jdesc.append((gate,'§Y下一步§!　'+z+'\\n\\n[Root.sst_plan_months] 月推演　合金期末 [Root.sst_end_alloys]，月单 [Root.sst_jpaid] 贸易额。\\n科研路线 [Root.sst_rtcount] 条　可同时负担的行动组合 [Root.sst_jfits] 套。\\n先按可配空岗计产，再检查军费与开工库存。执行一项后重新计算。',
        '§YNext move§!   '+e+'\\n\\n[Root.sst_plan_months] months. Closing alloys [Root.sst_end_alloys], orders [Root.sst_jpaid] trade/mo.\\n[Root.sst_rtcount] routes, [Root.sst_jfits] affordable packages. Refresh after acting.'))
    jbutton.append(B(951 if idx==9 else 801 if idx==10 else 802 if idx==5 else 803 if idx==6 else target,L('sst_jgo','查看首选行动','Review first action'),when=gate))
jsteps=combined11()
cpage(701,'联合作战与发展计划','Joint development plan',jdesc,view11(jsteps),[B(1601,'sst_nav_1601'),B(1401,'sst_nav_1401'),B(1501,'sst_nav_1501')]+jbutton+[B(1001,'sst_nav_1001'),B(1101,'sst_nav_1101'),B(901,'sst_long_home'),B(951,'sst_nav_951'),home12,budget11,compare11,planets11,ships11,routes11,flows11,p10set,p10home,close])
packdesc=[]
for n in range(8):
    names='、'.join(z for i,z in [(1,'法令'),(2,'增援'),(4,'巨构')] if i&n) or '先留存资源'
    en=', '.join(z for i,z in [(1,'Edicts'),(2,'Reinforcement'),(4,'Project')] if i&n) or 'Hold reserves'
    packdesc.append((p10eq('jpack',n),'§Y同时可负担　'+names+'§!\\n扣除组合后预计期末余额\\n合金 [Root.sst_jbalance_alloys]　食物 [Root.sst_jbalance_food]　水晶 [Root.sst_jbalance_rare_crystals]\\n凝聚力 [Root.sst_jbalance_unity]　贸易额 [Root.sst_jbalance_trade]\\n\\n比较八种组合，按剩余预算重选舰队。先保供，再比可覆盖的行动数，同数战时优先舰队、平时优先巨构、科研目标优先法令。未计未来收益和新增舰队维护。能负担不代表应全开。',
        '§YAffordable · '+en+'§!\\nClosing alloys [Root.sst_jbalance_alloys], food [Root.sst_jbalance_food], crystals [Root.sst_jbalance_rare_crystals], unity [Root.sst_jbalance_unity], trade [Root.sst_jbalance_trade].\\nEight subsets. Re-select fleet after reservations. Prefer more affordable actions, ties favor fleet in war, project in peace, edicts for science. Excludes future gains and new fleet upkeep.'))
cpage(702,'同一笔钱能做几件事？','Joint budget',packdesc,jsteps+[rd('jbalance_'+k,1) for k in _jresources],
      [home12,ships11,B(641,'sst_nav_641'),B(609,'sst_nav_609'),flows11,home11,close])
baseview11=view11(joint11_inputs())
cpage(703,'战平对照 · 同样的岗位和买单','Same staff and orders',[
 (gate,head+'\\n期末合金 / 食物，最后一行取中点。\\n无新增损失　[Root.sst_jpeacea] / [Root.sst_jpeacef]\\n每季均摊　[Root.sst_jsteadya] / [Root.sst_jsteadyf]\\n前半程双倍　[Root.sst_jearlya] / [Root.sst_jearlyf]\\n\\n常规 / 连败每季余 [Root.sst_jyard] / [Root.sst_jburstdays] 船坞日。负数是缺口。连败时中点还要补 [Root.sst_jfirstneed] 组冶金的产量，未保证原料或空岗。未扣额外投资。',
    eng+'\\nAlloys / food. Final except early midpoint.\\nPeace [Root.sst_jpeacea] / [Root.sst_jpeacef]\\nSteady [Root.sst_jsteadya] / [Root.sst_jsteadyf]\\nEarly [Root.sst_jearlya] / [Root.sst_jearlyf]\\nSpare yard-days/quarter [Root.sst_jyard] / [Root.sst_jburstdays]. Additional early forge groups [Root.sst_jfirstneed] before inputs. Before optional investments.')
 for gate,head,eng in [(p10gt('jsample'),'和平假设每季一艘基础舰。','Peace, hypothetical one basic hull per quarter.'),
 (p10eq('jsample',0)+' '+p10gt('warn')+' '+p10eq('warx',0),'常规需 [Root.sst_jbefore] 组冶金，战备调整 [Root.sst_jguardgroups] 组。','Base [Root.sst_jbefore] forge groups, readiness adjustment [Root.sst_jguardgroups].'),
 (p10eq('jsample',0)+' '+p10or(p10eq('warn',0),p10gt('warx')),'缺完整样本。请先选择战损，表中仅计已知部分。','Incomplete. Select losses. Known charges only.')]],baseview11,[B(802,'sst_nav_802'),modes,flows11,p10yard,home11,close])
cpage(704,'调岗后的物资与月单','Adjusted supply',(
    '每月增购 / 期末余额，未扣自选投资。\\n'+ledger10(0).replace('sst_order_alloys','sst_jbuy')+'\\n\\n月付 [Root.sst_jpaid]，增购 [Root.sst_jextra] 合金补缺。只按现价，核对已有订单再手动决定。',
    'Buy/mo and closing stocks before optional expenses.\\n'+ledger10(1).replace('sst_order_alloys','sst_jbuy')+'\\nOrders [Root.sst_jpaid] trade/mo, including [Root.sst_jextra] extra alloys to cover missing staff. Manual confirmation.'),baseview11+[rd('end_'+k,1) for k in tracked+['unity']],[B(803,'sst_nav_803'),planets11,compare11,budget11,home11,close])
