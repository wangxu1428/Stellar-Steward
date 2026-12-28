"""Contact-window yard and cash test. Native country events only.

Comparable to research.arrival14.envelope on its seven-resource basis.
Queue, transit, cutoff and optional room are hypotheses. No speed or price
modifiers, growth, existing spending plans, new trades or ship orders.
"""
_AR14_KEYS=('minerals','energy','food','alloys','rare_crystals','trade','consumer_goods')
_AR14_TITLES=('矿物','能量','食物','合金','稀有水晶','贸易','消费品')
_AR14_WINDOWS=(150,360,90)


def _ar14_search():
    # Both durations are in [60,90). The first monthly upkeep is due on m+3.
    # Latest possible starts dominate earlier starts at the same hull count.
    # An initial zero-order trial detects deficits even without new ships.
    # The vanilla capacity cap is 9999, so 12 bisections suffice at size >= 4.
    monthly=[mathv('arorder',0),
        Cond(p10eq('armonth','sst_arnext')+' '+check('armonth','<=','sst_arlast'),block([
            mathv('arorder','sst_arbatch'),inc('arnext','sst_arstep'),mathv('arbatch','sst_arslots')]))]
    for i,name in enumerate(_AR14_KEYS,1):
        suffix=str(i)
        k='arcash'+suffix
        bill=[inc(k,'sst_arnet'+suffix)]
        if name in ('alloys','energy','food','trade'):
            bill.extend([mathv('arpaid','sst_aractive',('*','sst_arup'+suffix)),sub(k,'sst_arpaid')])
        monthly.append(Cond(p10gt('armonth'),block(bill)))
        if name in ('food','alloys'):
            price='sst_arfood' if name=='food' else 'sst_arprice'
            monthly.extend([mathv('arpaid','sst_arorder',('*',price),('*',1000)),sub(k,'sst_arpaid')])
        monthly.append(Cond(p10eq('arfailed',0)+' '+check(k,'<',0),block([
            mathv('arfailed',1),mathv('arbad',i),mathv('arbmonth','sst_armonth'),
            mathv('arshort','sst_'+k,('*',-1),('/',1000))])))
    monthly.extend([mathv('aractive','sst_arlag2'),mathv('arlag2','sst_arlag1'),
                    inc('arlag1','sst_arorder'),inc('armonth',1)])
    test=[mathv('artry',0),Cond(check('arlo','>=',0),
                block([mathv('artry','sst_arlo',('+','sst_arhi'),('/',2)),floor('artry')])),
          mathv('arwaves',0),mathv('arstart',-1),mathv('arnext',-1),mathv('arfirst',0),
          Cond(p10gt('artry'),block([
              mathv('arwaves','sst_artry',('/','sst_arslots')),ceil('arwaves'),
              mathv('arback','sst_arwaves',('-',1),('*','sst_arstep')),
              mathv('arstart','sst_arlast',('-','sst_arback')),mathv('arnext','sst_arstart'),
              mathv('arfront','sst_arwaves',('-',1),('*','sst_arslots')),
              mathv('arfirst','sst_artry',('-','sst_arfront'))])),
          mathv('arbatch','sst_arfirst')]
    test.extend(mathv('ar'+k,0) for k in ('active','lag1','lag2','month','failed'))
    test.extend(mathv('arcash'+str(i),'sst_arstock'+str(i)) for i in range(1,8))
    test.append('while = { count = 13 '+Cond(check('armonth','<=','sst_armonths')+' '+p10eq('arfailed',0),block(monthly))+' }')
    test.append(Cond(p10gt('arfailed'),mathv('arhi','sst_artry'),
              block([mathv('arlo','sst_artry'),mathv('arfirstday','sst_arstart',('*',30)),
                     mathv('arfirstn','sst_arfirst'),mathv('arbatches','sst_arwaves')])))
    return 'while = { count = 13 '+block([
        mathv('arrange','sst_arhi',('-','sst_arlo')),
        Cond(check('arrange','>',1),block(test))])+' }'


def arrival14_calc():
    # Only the fixed modules measured in lab.progress and the completed
    # shipyard stages count, never their construction sites or passive speed.
    w=hz14_prefs()+[
        mathv('ardead',150),Cond('is_variable_set = ssw_ardead',mathv('ardead','ssw_ardead')),
        Cond('NOR = { '+' '.join(p10eq('ardead',n) for n in _AR14_WINDOWS)+' }',mathv('ardead',150)),
        mathv('armonths','sst_ardead',('/',30)),mathv('arlocal',0),mathv('armega',0),
        'every_owned_starbase = { root = { '+inc('arlocal','prev.value:sst_yards_here')+' } }',
        'every_owned_megastructure = { '+block([
            Cond('is_megastructure_type = mega_shipyard_'+t,'root = { '+inc('armega',n)+' }')
            for t,n in (('1',5),('2',10),('3',20),('restored',20))])+' }',
        mathv('arslots','sst_arlocal',('+','sst_armega')),floor('arslots'),low('arslots'),
        mathv('arcap','trigger:max_naval_capacity'),mathv('arused','trigger:used_naval_capacity_integer'),
        mathv('arroom','sst_arcap',('-','sst_arused')),floor('arroom'),low('arroom'),
        Cond(p10gt('hzroom')+' '+check('arroom','>','sst_hzroom'),mathv('arroom','sst_hzroom')),
        mathv('arwhy',1),mathv('arbio',0)]
    for k,v in {'days':60,'size':5,'price':110,'food':0,'step':2,'up2':1000,'up3':0,'up4':500,'up6':1000}.items():
        w.append(mathv('ar'+k,v))
    w.append(Cond('uses_standard_ship_sizes = yes country_uses_bio_ships = no is_beastmasters_empire = no',
                  Cond(unlock('m1'),mathv('arwhy',0),mathv('arwhy',2))))
    bio=[mathv('ar'+k,v) for k,v in {'bio':1,'days':75,'step':3,'size':4,'price':76,'food':210,
                                      'up2':0,'up3':1000,'up4':250,'up6':800}.items()]
    bio.append(Cond('has_biogenesis_dlc = yes',
                    Cond(unlock('bio'),mathv('arwhy',0),mathv('arwhy',3)),mathv('arwhy',4)))
    w.append(Cond('country_uses_bio_ships = yes is_beastmasters_empire = no',block(bio)))
    w.extend([mathv('arbycap','sst_arroom',('/','sst_arsize')),floor('arbycap'),
              mathv('arleave','sst_ardead',('-','sst_hztravel')),
              mathv('aropen','sst_hzqueue',('/',30)),ceil('aropen'),
              mathv('arlast','sst_arleave',('-','sst_ardays'),('/',30)),floor('arlast'),
              mathv('arrounds','sst_arlast',('-','sst_aropen'),('/','sst_arstep')),floor('arrounds'),
              inc('arrounds',1),low('arrounds'),
              mathv('arbytime','sst_arrounds',('*','sst_arslots')),
              mathv('arceiling','sst_arbycap'),
              Cond(check('arceiling','>','sst_arbytime'),mathv('arceiling','sst_arbytime')),
              mathv('arlastday','sst_arlast',('*',30)),
              mathv('ardepart','sst_arlastday',('+','sst_ardays')),
              mathv('ararrive','sst_ardepart',('+','sst_hztravel'))])
    for i,name in enumerate(_AR14_KEYS,1):
        for k,source in (('stock','stock'),('net','flow')):
            dst='ar'+k+str(i)
            w.extend([mathv(dst,'value:sst_'+source+'_'+name,('*',1000)),floor(dst)])
    w.extend(mathv('ar'+k,0) for k in ('bad','bmonth','short','upper','lower','firstn','batches','firstday'))
    for i,fail in enumerate((check('arcap','<=',0),p10eq('arbycap',0),p10eq('arslots',0),
                             p10eq('arrounds',0),check('arcap','>',9999)),5):
        w.append(Cond(p10eq('arwhy',0)+' '+fail,mathv('arwhy',i)))
    search=[mathv('arlo',-1),mathv('arhi','sst_arceiling',('+',1)),_ar14_search(),
            Cond(check('arlo','<',0),mathv('arwhy',10),
                 Cond(p10eq('arlo',0),mathv('arwhy',11),mathv('arupper','sst_arlo')))]
    w.append(Cond(p10eq('arwhy',0),block(search)))
    # With flat net and nondecreasing upkeep, cash after reserving all launch
    # costs at day zero is concave in month. Its minima are at the endpoints.
    # The optimized plan already satisfies the latter. Limit its size by cash now.
    w.append(mathv('arlower','sst_arupper'))
    for i,key in ((4,'price'),(3,'food')):
        w.append(Cond(p10gt('ar'+key),block([
            mathv('arnow','sst_arstock'+str(i),('/',1000),('/','sst_ar'+key)),floor('arnow'),low('arnow'),
            Cond(check('arlower','>','sst_arnow'),mathv('arlower','sst_arnow'))])))
    w.extend([mathv('arbill','sst_arupper',('*','sst_arprice')),
              mathv('arfoodbill','sst_arupper',('*','sst_arfood')),
              mathv('aralloys','sst_arstock4',('/',1000)),mathv('arflow','sst_arnet4',('/',1000)),
              mathv('arfoodnow','sst_arstock3',('/',1000)),mathv('arfoodnet','sst_arnet3',('/',1000)),
              rd('aralloys',2),rd('arflow',2),rd('arfoodnow',2),rd('arfoodnet',2)])
    return w


def arrival14_init(home_id=1101,home_key='sst_nav_1101'):
    home=B(home_id,home_key)
    overview=nav(1301,'接敌前能补几艘？','Reinforcements before contact')
    detail=nav(1302,'开工批次与资金缺口','Launch schedule and budget')
    w=arrival14_calc()
    toggles=[]
    for key,values,cn,en in (
        ('ardead',_AR14_WINDOWS,'接敌日','Contact day'),
        ('hzqueue',_HZ_PREFS['queue'],'排队天数','Queue days'),
        ('hztravel',_HZ_PREFS['travel'],'航行天数','Travel days'),
        ('hzroom',_HZ_PREFS['room'],'指挥余量','Command room')):
        for i,n in enumerate(values):
            nxt=values[(i+1)%len(values)]
            text=f' {n} → {nxt}'
            toggles.append(B(1301,L('sst_ar_'+key+'_'+str(n),cn+text,en+text),
                'set_variable = { which = ssw_'+key+' value = '+str(nxt)+' }',p10eq(key,n)))
    stamp=('假设第 [Root.sst_ardead] 天接敌，排队 [Root.sst_hzqueue] 天，航行 [Root.sst_hztravel] 天。\\n',
           'Contact assumed day [Root.sst_ardead], queue [Root.sst_hzqueue] days, transit [Root.sst_hztravel] days.\\n')
    limits=('普通槽 [Root.sst_arlocal] + 巨型船坞 [Root.sst_armega]。舰容 [Root.sst_arused] / [Root.sst_arcap]。\\n指挥余量 [Root.sst_hzroom]（0 不筛选）。排队、航行与指挥设置和联算共用。',
            'Base lanes [Root.sst_arlocal] + mega [Root.sst_armega]. Naval use [Root.sst_arused] / [Root.sst_arcap].\\nCommand room [Root.sst_hzroom] (0 unchecked). Queue, transit and room shared with planner.')
    hulls=(('导弹护卫 · 110 合金 / 5 舰容 / 60 天','Missile corvette · 110 alloys / 5 cap / 60 days'),
           ('哨戒颚蚁幼体 · 76 合金 + 210 食物 / 4 舰容 / 75 天','Young picket mauler · 76 alloys + 210 food / 4 cap / 75 days'))
    rows=[]
    for bio,(zh,en) in enumerate(hulls):
        rows.append((p10eq('arwhy',0)+' '+p10eq('arbio',bio),
            stamp[0]+zh+'\\n\\n§G现款预留 [Root.sst_arlower] 艘§!   按月付款至多 §Y[Root.sst_arupper] 艘§!\\n时间上限 [Root.sst_arbytime]，余量上限 [Root.sst_arbycap]。\\n'+limits[0]+'\\n仅演示补舰量级，请核对实际图纸和空槽。',
            stamp[1]+en+'\\n\\n§GReserve now [Root.sst_arlower]§!   Pay monthly up to §Y[Root.sst_arupper]§!\\nTime limit [Root.sst_arbytime], capacity limit [Root.sst_arbycap].\\n'+limits[1]+'\\nIllustrative only. Check actual designs and free slots.'))
    failures=[
        ('兽群或特殊舰体不适用。','Unsupported fauna or nonstandard hull.'),
        ('导弹护卫图纸缺少舰体或组件科技。','Missing hull or module tech for the missile corvette.'),
        ('哨戒颚蚁完整成长图纸的科技未齐。','Missing tech for the full mauler growth design.'),
        ('此生物舰示例需要生物创世纪。','Mauler example requires BioGenesis.'),
        ('舰容上限为零或尚未读到。','Naval cap unavailable or zero.'),
        ('剩余舰容或指定指挥余量不足一艘。','Insufficient naval or command room for one more hull.'),
        ('没有已建的基础造舰槽。','No completed base shipyard lanes.'),
        ('排队、建造和航行后无法按期抵达。','Queue, construction and transit exceed the deadline.'),
        ('舰容超出原版上限，无法可靠推算。','Naval cap exceeds the supported vanilla limit.'),
        ('不增援也会出现负余额，请先补缺口。','Baseline runs short even without any new ships.'),
        ('工期允许，预算不足以支持一艘。','Time available, budget insufficient for one hull.')]
    for i,(zh,en) in enumerate(failures,1):
        rows.append((p10eq('arwhy',i),stamp[0]+'\\n§Y'+zh+'§!\\n\\n'+limits[0],
                     stamp[1]+'\\n§Y'+en+'§!\\n\\n'+limits[1]))
    cpage(1301,'接敌前能补几艘？','Reinforcements before contact',rows,w,
          [detail,*toggles,home,close])
    costs=('合金 库存 / 月净 [Root.sst_aralloys] / [Root.sst_arflow]，食物 [Root.sst_arfoodnow] / [Root.sst_arfoodnet]。\\n',
           'Stock / monthly net · alloys [Root.sst_aralloys] / [Root.sst_arflow], food [Root.sst_arfoodnow] / [Root.sst_arfoodnet].\\n')
    rules=('\\n最晚出发日 = 接敌日 − 航程。按月倒排开工。\\n余额 = 上月余额 + 月净 − 开工费 − 新舰维护（完工次月起）。七项都须非负。假设基础槽可用。忽略交易、其他支出、成长与造价工速修正。仅演示产能。',
           '\\nLatest departure = contact − transit. Schedule backward by month.\\nBalance = prior cash + net − starts − upkeep from month after build. Seven balances must stay nonnegative. Assumes base lanes, fixed net, no other spending, trades, growth or modifiers.')
    steps=('第 [Root.sst_arfirstday] 天开 [Root.sst_arfirstn] 艘，共 [Root.sst_arbatches] 批，末批第 [Root.sst_arlastday] 天开。\\n第 [Root.sst_ardepart] 天齐发（最晚 [Root.sst_arleave]），第 [Root.sst_ararrive] 天抵达。\\n合计 [Root.sst_arbill] 合金，食物 [Root.sst_arfoodbill]。\\n',
           'Start [Root.sst_arfirstn] day [Root.sst_arfirstday]. [Root.sst_arbatches] waves, last start day [Root.sst_arlastday].\\nDepart day [Root.sst_ardepart] (latest [Root.sst_arleave]), arrive day [Root.sst_ararrive].\\nTotal [Root.sst_arbill] alloys and [Root.sst_arfoodbill] food.\\n')
    rows=[(p10eq('arbad',0)+' '+p10eq('arwhy',0),steps[0]+costs[0]+rules[0],steps[1]+costs[1]+rules[1]),
          (p10eq('arbad',0)+' '+p10gt('arwhy'),stamp[0]+'未生成可用批次，请先核对接敌页的条件。\\n'+costs[0]+rules[0],
           stamp[1]+'No schedule. Review the contact screen.\\n'+costs[1]+rules[1])]
    for i,(key,cn) in enumerate(zip(_AR14_KEYS,_AR14_TITLES),1):
        for case,zh,en in ((0,'再补一艘','One more hull'),(10,'不补舰','Baseline'),(11,'只造一艘','One hull')):
            rows.append((p10eq('arbad',i)+' '+p10eq('arwhy',case),
                (steps[0] if case==0 else costs[0])+zh+'，第 [Root.sst_arbmonth] 月缺'+cn+' [Root.sst_arshort]（0 是今天）。\\n'+rules[0],
                (steps[1] if case==0 else costs[1])+en+' short [Root.sst_arshort] '+key.replace('_',' ')+' in month [Root.sst_arbmonth] (0 today).\\n'+rules[1]))
    cpage(1302,'开工批次与资金缺口','Launch schedule and budget',rows,w,[overview,home,close])
