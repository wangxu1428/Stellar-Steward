"""On-demand 24-settlement joint decision. Player actions always remain manual.

One 100-pop team in an already open role, plus one separately staffed build
chain OR a move. The second action cannot consume the first team's pops or
its vacancy. Charge selected commitments once against raw stocks. Each fleet
program has an immediate and a last-on-time payment date, not an interpolated
time. Ties favour fewer actions, fewer market purchases and earlier arrival.
"""
_HZ_PREFS={'deadline':(12,6,24),'queue':(0,30,90),'travel':(30,0,90),'room':(0,10,30,60,120),'market':(1,0)}
_HZ_ROLES=('',*LA14_OPEN_LABELS)
_HZ_RES={'alloys':('合金','alloys'),'food':('食物','food'),'minerals':('矿物','minerals'),
         'energy':('能量','energy'),'consumer_goods':('消费品','consumer goods'),
         'volatile_motes':('易爆微粒','motes'),'rare_crystals':('稀有水晶','crystals'),
         'exotic_gases':('异星天然气','gases'),'trade':('贸易','trade'),
         'sr_zro':('泽珞','Zro'),'sr_dark_matter':('暗物质','dark matter'),
         'sr_living_metal':('活体金属','living metal'),'unity':('凝聚力','unity'),
         'influence':('影响力','influence')}
assert set(_HZ_RES)==set(FLOW14_RES)
_HZ_PICK=('role','build','yard','id','pay','arrival','count','over','n1','n2','m1','m2','c1','c2',
          'shipa','shipf','shipc','bill','rank','score','actions','orders','gap','why','resource','month')


def hz14_prefs():
    w=[]
    for name,values in _HZ_PREFS.items():
        k='hz'+name
        w.extend([mathv(k,values[0]),Cond('is_variable_set = ssw_'+k,mathv(k,'ssw_'+k)),
                  Cond('NOR = { '+' '.join(p10eq(k,v) for v in values)+' }',mathv(k,values[0]))])
    return w


def hz14_fixed():
    # This is a separate budget, never the projected end_* values from a
    # longer horizon. Do not also charge jfl*: fleet choices are re-opened.
    w=flow14_init()+[mathv('qmarket','sst_hzmarket'),
        Cond(p10gt('jed'),block([inc('qnow_unity','sst_paid'),sub('qnet_unity','sst_bill'),
                                 sub('qnet_trade','sst_overhead')])),
        Cond(p10gt('jmega'),block([inc('qnow_'+r,'sst_mg'+r) for r in ('alloys','unity','food')]+
                                  [inc('qnow_alloys','sst_mgreserve')])),
        Cond('NOT = { '+p10eq('origin',9)+' }',block([mathv('qloss_'+r,'sst_war'+k)
             for r,k in [('alloys','a'),('food','f'),('rare_crystals','c')]])),
        mathv('hzwant',0),Cond(p10or(p10gt('jmil'),p10gt('jship')),mathv('hzwant',1)),
        mathv('hzblock',0),Cond(p10or(p10gt('yrunpriced'),p10eq('origin',0)),mathv('hzblock',1))]
    return w


def _hz14_gain(vector,role,teams):
    dst='q'+vector+'_'
    if role=='a':
        return [mathv('hzin','sst_py',('*',teams)),inc(dst+'alloys','sst_hzin'),
                mathv('hzout','sst_pb',('*',teams)),Cond('is_catalytic_empire = yes',
                    sub(dst+'food','sst_hzout'),sub(dst+'minerals','sst_hzout'))]
    return [mathv('hzin','sst_wly'+role,('*',teams)),inc(dst+_wlres[role],'sst_hzin')]


def _hz14_labor():
    # No paid action is repeated in the base plan. A local reassignment is
    # immediately available, so it changes net revenue from month one.
    w=[]
    for number,role in enumerate(_HZ_ROLES[1:],1):
        w.append(Cond(p10eq('hzxrole',number),block(_hz14_gain('net',role,1))))
    for i,seq in _la14_sequences.items():
        p='sst_la'+str(i)+'_'
        pay=[mathv('hzx'+v,p+v) for v in ('n1','n2','m1','m2','c1','c2')]
        pay.extend([mathv('qbuild_minerals',p+'c1'),mathv('qfinish_m',p+'m1'),
                    sub('qprod_energy',p+'u1'),*_hz14_gain('prod',seq[0],p+'n1')])
        if len(seq)>1:
            pay.extend([mathv('qbuild2_m',p+'m1'),mathv('qbuild2_minerals',p+'c2'),
                        mathv('qfinish2_m',p+'m2'),sub('qprod2_energy',p+'u2'),
                        *_hz14_gain('prod2',seq[1],p+'n2')])
        w.append(Cond(p10eq('hzxbuild',i),block(pay)))
    w.append(Cond(p10eq('hzxbuild',7),block([mathv('qmove_energy','sst_mve'),mathv('qmove_unity','sst_mvu'),
                    mathv('hzxn1',1),*_hz14_gain('moveprod','a',1)])))
    return w


def _hz14_fleet():
    w=[]
    for i in (1,2):
        p='sst_yr'+str(i)+'_'
        action=[mathv('hzx'+out,p+key) for out,key in (('id','id'),('over','over'),('count','n'),
                    ('shipa','a'),('shipf','f'),('shipc','c'))]
        action.extend([mathv('qyard_m','sst_hzxpay'),mathv('qyard_alloys',p+'a'),mathv('qyard_food',p+'f'),
                  mathv('qyard_rare_crystals',p+'c'),mathv('hzxarrival','sst_hzxpay',('*',30),('+',p+'arrive')),
                  mathv('hzxrank',3-i)])
        w.append(Cond(p10eq('hzxyard',i),block(action)))
    return w


def _hz14_rank():
    # Compare deltas using one common price vector. A purchased resource is
    # credited once at the same quote paid by the trade ledger. Buying it to
    # hoard it cannot create value. Use base prices only for an unavailable
    # observable price. Influence and science are not traded for this score.
    w=[inc('hztry',1),mathv('hzxbill','sst_qbill'),mathv('hzxactions',0),mathv('hzxorders',0),
       mathv('hzxscore','sst_qend_trade',('-','sst_qstock_trade'),('+','sst_qend_unity'),('-','sst_qstock_unity'))]
    for k in ('role','build','yard'):
        w.append(Cond(p10gt('hzx'+k),inc('hzxactions',1)))
    for r in res:
        w.extend([mathv('hzworth','sst_qend_'+r,('-','sst_qstock_'+r),('*','sst_plan_price_'+r)),
                  inc('hzxscore','sst_hzworth'),inc('hzxorders','sst_qbuy_'+r)])
    w.extend([mathv('hzx'+k,'sst_q'+k) for k in ('month','resource','gap','why')])
    take=[mathv('hz'+k,'sst_hzx'+k) for k in _HZ_PICK]
    for r in FLOW14_RES:
        take.extend(mathv('hz'+k+'_'+r,'sst_q'+k+'_'+r) for k in ('min','end','need','buy'))
    take.extend([mathv('hzok','sst_qok'),mathv('hzseen',1)])
    keep=joint_effect(block(take))
    tie=p10or(check('hzxorders','<','sst_hzorders'),
              p10eq('hzxorders','sst_hzorders')+' '+p10or(check('hzxactions','<','sst_hzactions'),
                p10eq('hzxactions','sst_hzactions')+' '+check('hzxarrival','<','sst_hzarrival')))
    good=p10or(p10eq('hzok',0),check('hzxrank','>','sst_hzrank'),
        p10eq('hzxrank','sst_hzrank')+' '+p10or(check('hzxscore','>','sst_hzscore'),
            p10eq('hzxscore','sst_hzscore')+' '+tie))
    # When no candidate clears the horizon, show the most distant first
    # shortfall. Do not present this diagnostic as permission to spend.
    bad=p10eq('hzok',0)+' '+p10or(p10eq('hzseen',0),check('qmonth','>','sst_hzmonth'),
                p10eq('qmonth','sst_hzmonth')+' '+check('hzxactions','<','sst_hzactions'))
    w.append(Cond(p10gt('qok'),block([inc('hzpass',1),
        Cond(p10gt('hzxyard'),inc('hzshipfit',1)),Cond(good,keep)]),Cond(bad,keep)))
    return w


def hz14_search():
    # The same effect is shared across all combinations. The inner ledger
    # never scans planets and no monthly on_action is registered.
    inputs=['role','build','yard','pay']
    state=['hz'+k for k in _HZ_PICK]+['hzx'+k for k in _HZ_PICK]
    state+=['hz'+v for v in ('ok','seen','try','pass','in','out','worth','shipfit')]
    state+=['hz'+k+'_'+r for r in FLOW14_RES for k in ('min','end','need','buy')]
    w=[mathv(k,0) for k in state]
    for r in ('energy','minerals','food','alloys'):
        w.append(mathv('hzbase_'+r,'sst_qnet_'+r))
    trial=flow14_reset()+[mathv('hzx'+k,0) for k in _HZ_PICK if k not in inputs]
    trial+=[mathv('qnet_'+r,'sst_hzbase_'+r) for r in ('energy','minerals','food','alloys')]
    trial+=_hz14_labor()+_hz14_fleet()+flow14_calc()+_hz14_rank()
    # Stellaris expands scripted effects on startup. There must be one call
    # to the ledger in the syntax tree, not one per hypothetical combination.
    def loop(k,n,body):
        return block([mathv(k,0),'while = { count = '+str(n)+' '+block(body+[inc(k,1)])+' }'])
    cases=[p10eq('hzslot',0)]
    schedule=[mathv('hzxyard',0),mathv('hzxpay',0)]
    for i in (1,2):
        k='yr'+str(i)+'_'
        enabled=p10gt('hzwant')+' '+p10gt(k+'ok')+(' '+p10eq('yrduplicate',0) if i==2 else '')
        for delay in (0,1):
            position=p10eq('hzslot',2*i-1+delay)
            cases.append(position+' '+enabled+(' '+p10gt(k+'start') if delay else ''))
            schedule.append(Cond(position,block([mathv('hzxyard',i),
                mathv('hzxpay','sst_'+k+'start' if delay else 0)])))
    fleet=loop('hzslot',5,[Cond(p10or(*cases),block(schedule+trial))])
    cells=[p10eq('hzxbuild',0)]
    for i in _la14_sequences:
        cells.append(p10eq('hzxbuild',i)+' '+p10gt('la'+str(i)+'_ok'))
    cells.append(p10eq('hzxbuild',7)+' '+' '.join(p10gt('mv'+k) for k in ('pair','manual','known')))
    world=loop('hzxbuild',8,[Cond(p10or(*cells),fleet)])
    roles=[p10eq('hzxrole',0)]+[p10eq('hzxrole',i)+' '+p10gt('laopen'+k) for i,k in enumerate(_HZ_ROLES[1:],1)]
    paths=[loop('hzxrole',len(_HZ_ROLES),[Cond(p10or(*roles),world)])]
    w.append(Cond(p10eq('hzblock',0),block(paths)))
    return w


def joint14_calc():
    return (jsteps+hz14_prefs()+labor14_calc()+move13_calc(search_all=True)+yard14_calc()+
            hz14_fixed()+hz14_search())
