"""Joint alternative, shipyard timing and order duration. All accounting is read-only."""
def yard12_steps():
    # 00_starbase_modules.txt shipyard, ordinary case. A free normal slot
    # is a hypothetical input. Never credit a slot in the base forecast.
    w=[mathv('ydopen','value:sst_stock_alloys',('-',50)),
       mathv('ydclose','sst_jsteadya',('-',50)),
       mathv('ydmid','sst_jearlya',('-',50)),
       mathv('ydgap','sst_ydmid',('*',-1)),low('ydgap'),
       mathv('ydwork','sst_ydgap',('/','sst_py')),ceil('ydwork'),
       mathv('ydfeed','sst_ydwork',('*','sst_pb')),
       mathv('ydstaff','sst_ydwork',('/','sst_jhalf')),ceil('ydstaff'),
       mathv('ydpeople','sst_ydstaff',('*',100)),
       mathv('ydenergy','sst_end_energy',('-','sst_plan_months'),('+',6)),
       mathv('ydafter','sst_jburstdays',('+','sst_one')),
       mathv('ydq','sst_quarters',('/',2)),
       mathv('ydold','sst_jburstdays',('*',-1)),low('ydold'),
       mathv('ydinitial','sst_ydold',('*',2)),
       mathv('ydstay','sst_ydold',('*','sst_ydq')),
       mathv('ydpost','sst_ydq',('-',2),('*','sst_ydafter')),
       mathv('ydnew','sst_ydinitial',('-','sst_ydpost')),low('ydnew'),
       mathv('ydrecover',0),mathv('ydflag',0),
       Cond(p10gt('ydinitial')+' '+p10gt('ydafter'),block([
            mathv('ydrecover','sst_ydinitial',('/','sst_ydafter')),ceil('ydrecover'),inc('ydrecover',2)]))]
    bad=p10or(*(check(k,'<',0) for k in ('ydopen','ydclose','ydmid','ydenergy','jearlyf','jearlyc','jsteadyf','jsteadyc')))
    for code,gate in [(1,p10or(p10eq('jdays',0),p10gt('warx'))),(2,p10eq('ydinitial',0)),
                      (3,bad),(4,p10gt('ydnew')),(5,'always = yes')]:
        w.append(Cond(p10eq('ydflag',0)+' '+gate,mathv('ydflag',code)))
    return w

def duration12_steps():
    # Keep the original primary order and the selected portfolio. With
    # constant net flows and quarter-end settlement, endpoint checks on each
    # linear segment suffice. Moving purchases earlier can only help cash in
    # alloys. Do not borrow expected returns or spend anticipated savings.
    w=[mathv('odmax','sst_plan_months'),mathv('odskip',0),mathv('odreduce',0),
       mathv('odfund','sst_jbalance_alloys'),mathv('odhalf','sst_jearlya',('-','sst_jflalloys')),
       Cond(p10gt('jmega'),sub('odhalf','sst_mgalloys')),mathv('odgate',0),
       mathv('odleft','sst_odfund'),mathv('odremain','sst_odhalf')]
    good=' '.join([p10gt('jbuy'),p10gt('px_alloys'),p10eq('pissues',0),p10eq('warx',0),
                   check('odfund','>=',0),p10or(p10eq('jwar',0),check('odhalf','>=',0))])
    body=[mathv('odgate',1),mathv('odskip','sst_odfund',('/','sst_jbuy')),floor('odskip'),
          _wlcap('odskip','plan_months'),
          Cond(p10gt('jwar'),block([mathv('odlimit','sst_odhalf',('/','sst_jbuy')),floor('odlimit'),
              inc('odlimit','sst_jhalf'),_wlcap('odskip','odlimit')])),
          sub('odmax','sst_odskip'),mathv('odcut','sst_odskip',('*','sst_jbuy')),
          sub('odleft','sst_odcut'),mathv('odreduce','sst_odcut',('*','sst_px_alloys')),
          mathv('odcutmid','sst_odskip',('-','sst_jhalf')),low('odcutmid'),
          mathv('odmidcost','sst_odcutmid',('*','sst_jbuy')),sub('odremain','sst_odmidcost')]
    w.append(Cond(good,block(body)))
    return w

yard12=nav(802,'加一座普通船坞能追回战损吗？','Will one more yard catch up?')
orders12=nav(803,'合金月单 · 何时停买','Alloy order · when to stop')
def f12links():
    return [B(i,'sst_nav_'+str(i),when=p10eq('jpack',mask)) for mask,i in _f12pageids.items()]
def joint12_home():
    choice=[]
    for m in range(8):
        for sw in ([0,1] if m&2 else [0]):
            gate=p10eq('jpack',m)+' '+p10eq('jswap',sw)
            title=packdesc[m][1].split('\\n')[0]
            eng=packdesc[m][2].split('\\n')[0]
            zh='';en=''
            if sw:
                zh='\\n已重选。单独首选需 [Root.sst_flalloys] 合金，联合方案需 [Root.sst_jflalloys]，开销差 [Root.sst_jdiff] 贸易等值。'
                en='\\nReselected. Standalone [Root.sst_flalloys] alloys vs joint [Root.sst_jflalloys]. Difference [Root.sst_jdiff] trade equivalent.'
            if m&2:
                zh+='\\n从下方查看入选的 [Root.sst_jflships] 艘舰，至少 [Root.sst_jfleta] 月。'
                en+='\\nOpen the selected [Root.sst_jflships] hulls below. At least [Root.sst_jfleta] months.'
            choice.append((gate,title+zh+'\\n组合后期末合金 [Root.sst_jbalance_alloys]。共 [Root.sst_jfits] 种非空组合可付。\\n\\n短线科研 [Root.sst_rtcount] 条。深层目标还差 [Root.sst_dtnum] 项，其中当前可研 [Root.sst_dtcan] 项。仅在抽到后考虑。\\n加船坞与缩短买单单独试算，未列入组合。',
                eng+en+'\\nClosing alloys [Root.sst_jbalance_alloys], [Root.sst_jfits] affordable action sets.\\n\\n[Root.sst_rtcount] short routes. Deep goal needs [Root.sst_dtnum] techs, [Root.sst_dtcan] researchable if offered. Yard and order timing are separate estimates.'))
    return choice
jt12=jsteps+tech12_calc()+[mathv('jdiff','sst_flprice',('-','sst_jflprice')),rd('jdiff',1),rd('jbalance_alloys',2)]
cpage(801,'联合重选 · 同一笔库存','Joint alternatives',joint12_home(),jt12,
      f12links()+[B(821,'sst_nav_821'),yard12,orders12,B(811,L('sst_f12compare','比较四种增援预算','Compare fleet budgets')),budget11,planets11,home11,close])
ydlines=[
 ('先选可计价战损。','Select a priced loss scenario.'),
 ('未见前半程积压。无需单为这组战损扩建。','No early backlog for these losses.'),
 ('资源不足。中点缺 [Root.sst_ydgap] 合金，相当于 100 人冶金 [Root.sst_ydwork] 个月，限期内至少需额外 [Root.sst_ydpeople] 人和 [Root.sst_ydfeed] 原料。另查开工、食物、水晶、能量。','Midpoint alloy gap [Root.sst_ydgap]. Extra forge group-months [Root.sst_ydwork], people ≥[Root.sst_ydpeople], inputs [Root.sst_ydfeed]. Check start, food, crystals and energy.'),
 ('扩建后到中点仍有积压。','Capacity still short at the midpoint.'),
 ('按总工时最早第 [Root.sst_ydrecover] 季末清完积压。','Earliest catch-up at end of quarter [Root.sst_ydrecover].')]
ydtext='\\n前半程每季双倍战损，和平无战损时按示例。\\n首两季共积压 [Root.sst_ydinitial] 船坞日，第 3 季起每季余 [Root.sst_ydafter] 日。中点积压从 [Root.sst_ydstay] 降至 [Root.sst_ydnew] 日。\\n\\n立付 50 合金后余 [Root.sst_ydopen]，中点 [Root.sst_ydmid]，期末 [Root.sst_ydclose]。完工起月耗 1 能量，期末 [Root.sst_ydenergy]。\\n假定普通空槽，180 天完工。不计额外投资、队列和整舰排程。'
ydenglish='\\nDouble losses in first half, sample in peace. First two quarters backlog [Root.sst_ydinitial] yard-days. Spare [Root.sst_ydafter]/quarter from Q3. Midpoint backlog [Root.sst_ydstay] to [Root.sst_ydnew].\\nAfter paying 50 alloys, [Root.sst_ydopen] now, [Root.sst_ydmid] midpoint, [Root.sst_ydclose] final. Upkeep 1 energy/mo after completion, [Root.sst_ydenergy] final. Assumes a free slot and 180 days. No other investments, queues or hull scheduling.'
cpage(802,'普通船坞 · 开工时点','Ordinary yard · timing',[(p10eq('ydflag',i),a+ydtext,b+ydenglish) for i,(a,b) in enumerate(ydlines,1)],
    joint11_inputs()+yard12_steps()+[rd('yd'+k,2) for k in ('open','mid','gap','close','energy','initial','after','stay','new')],
    [planets11,compare11,modes,p10yard,home12,home11,close])
odtext='\\n原计划每月增购 [Root.sst_jbuy] 合金，期限 [Root.sst_plan_months] 个月。\\n只缩短增购的合金月单，保留组合和原有订单。按现价、恒定净产、季末补舰估算。价格、战损或岗位变化时重算。由你确认下单与撤单。'
oden='\\nAdditional [Root.sst_jbuy] alloys/mo over [Root.sst_plan_months] months. Only shorten the additional order. Keep existing orders and the chosen package. Fixed prices, steady flows, quarter-end payments. Refresh on changes. Place and cancel manually.'
cpage(803,'合金月单 · 最早停买时点','Alloys · earliest stop',[
 (p10eq('jbuy',0),'没有新增合金月单。'+odtext,'No new alloy order.'+oden),
 (p10gt('jbuy')+' '+p10eq('odgate',0),'缺口或战损风险未排除，暂不给停买时间。'+odtext,'Risk unresolved. No stop time.'+oden),
 (p10gt('odgate'),'连续买 [Root.sst_odmax] 个月后复核停单，可少买 [Root.sst_odskip] 个月，节省约 [Root.sst_odreduce] 贸易额，期末余 [Root.sst_odleft] 合金。'+odtext,'Review after [Root.sst_odmax] months. Skip [Root.sst_odskip] months, save ~[Root.sst_odreduce] trade. Closing alloys [Root.sst_odleft].'+oden)],
    jsteps+duration12_steps()+[rd('odreduce',2),rd('odleft',2)],[flows11,budget11,compare11,home12,home11,close])
