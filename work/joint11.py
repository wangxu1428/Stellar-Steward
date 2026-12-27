"""Joint planner. Economic totals are corrected once for actually assignable staff."""
L('sst_joint_home','联合作战与发展计划','Joint development plan')
def base11():
    # In readiness mode guard against the same losses settling in the
    # first half of the horizon. New workers still require real local slots.
    w=choose_plan()+[mathv('jwar',0),Cond(p10or('is_at_war = yes',p10gt('warn'),p10gt('warx')),mathv('jwar',1)),
         mathv('jbefore','sst_pgroups'),mathv('jguard',0),mathv('jguardgroups',0)]
    adjust=[mathv('jguard',1),mathv('jallbill','sst_wara',('*','sst_quarters')),
            mathv('jneed','sst_jallbill',('-','sst_end_alloys'),('-','value:sst_stock_alloys'),('/','sst_plan_months')),
            low('jneed'),mathv('jguardgroups','sst_jneed',('/','sst_py')),ceil('jguardgroups'),
            mathv('jroom','sst_pcap',('-','sst_pgroups')),low('jroom'),
            Cond('is_catalytic_empire = yes',block([
               mathv('jfbill','sst_warf',('*','sst_quarters')),
               mathv('jfroom','sst_end_food',('+','value:sst_stock_food'),('-','sst_jfbill'),('/','sst_plan_months'),('/','sst_pb')),
               floor('jfroom'),mathv('jminroom','sst_pgroups',('*',-1)),
               Cond(check('jfroom','<','sst_jminroom'),mathv('jfroom','sst_jminroom')),
               _wlcap('jroom','jfroom')])),
            _wlcap('jguardgroups','jroom'),inc('pgroups','sst_jguardgroups'),
            mathv('jforged','sst_jguardgroups',('*','sst_py'),('*','sst_plan_months')),inc('end_alloys','sst_jforged'),
            mathv('jraw','sst_jguardgroups',('*','sst_pb')),inc('pdraw','sst_jraw'),
            Cond('is_hive_empire = yes is_catalytic_empire = no',sub('supply','sst_jraw')),
            mathv('jtotalraw','sst_jraw',('*','sst_plan_months')),
            Cond('is_catalytic_empire = yes',sub('end_food','sst_jtotalraw'),sub('end_minerals','sst_jtotalraw'))]
    w.append(Cond(p10mode(2)+' '+p10gt('warn')+' '+p10eq('warx',0),block(adjust)))
    return w
def joint11_inputs():
    return base11()+world11_calc()+post_staff11() if _staffready11 else base11()
def post_staff11():
    w=[mathv('pissues',0),mathv('jextra',0),mathv('jbudget','sst_pcash'),mathv('jbuy','sst_order_alloys'),
       mathv('jpaid','sst_pspending'),mathv('jmax',10,('-','sst_order_alloys'))]
    # Restore feed and remove unfunded output before admitting any investment.
    for k in _wlres.values():w.append(mathv('end_'+k,'sst_wlend_'+k))
    # The staffing pass may have disproved the cheapest theoretical plan.
    # Rescue it only within the same remaining trade envelope and cap.
    w.extend([mathv('jrescue','sst_wlshort'),
        Cond(p10gt('jguard'),block([
           mathv('jsurge','sst_jallbill',('-','sst_end_alloys'),('-','value:sst_stock_alloys')),
           Cond(check('jsurge','>','sst_jrescue'),mathv('jrescue','sst_jsurge'))]))])
    w.append(Cond(p10gt('jrescue')+' '+p10gt('px_alloys'),block([
        mathv('jextra','sst_jrescue',('/','sst_plan_months')),ceil('jextra'),
        mathv('jafford','sst_jbudget',('/','sst_px_alloys')),floor('jafford'),low('jafford'),
        _wlcap('jextra','jafford'),_wlcap('jextra','jmax'),
        mathv('jcost','sst_jextra',('*','sst_px_alloys')),inc('jpaid','sst_jcost'),sub('jbudget','sst_jcost'),
        inc('jbuy','sst_jextra'),mathv('jout','sst_jextra',('*','sst_plan_months')),inc('end_alloys','sst_jout'),
        mathv('jout','sst_jcost',('*','sst_plan_months')),sub('end_trade','sst_jout')])))
    for k in tracked+['unity']:
        w.append(Cond(check('end_'+k,'<',0),inc('pissues',1)))
    for i,k in enumerate('pst'):
        num=str(i)
        w.extend([mathv('jlab','sst_wl'+k,('*',3)),inc('ttflow'+num,'sst_jlab'),
                  mathv('ttmonthly'+num,'sst_ttflow'+num,('*','sst_ttspeed'+num))])
    for i,k in enumerate('efma'):
        w.extend([mathv('jadded','sst_wl'+k,('*',100)),inc('staff'+str(i),'sst_jadded')])
    # Future war and peace, keeping market and staffing fixed. Do not rely
    # on projected subsidies, extra science, sales or megastructure output.
    w+=[mathv('jwarcost','sst_wara'),mathv('jwarfood','sst_warf'),mathv('jdays','sst_ward'),mathv('jsample',0)]
    for gate,ref in [(bio_ok,mauler),(metal_ok,basic)]:
        w.append(Cond(p10eq('jwar',0)+' '+gate,block([mathv('jwarcost',ref['a']),mathv('jwarfood',ref['f']),mathv('jdays',ref['d']),mathv('jsample',1)])))
    w.extend([mathv('jhalf','sst_plan_months',('/',2)),mathv('jyard','sst_effective',('-','sst_jdays')),
              mathv('jburstdays','sst_jyard',('-','sst_jdays')),mathv('jexposed',0)])
    for r,cost,name in [('alloys','jwarcost','a'),('food','jwarfood','f'),('rare_crystals','warc','c')]:
        w.extend([mathv('jtotal','sst_war'+name,('*','sst_quarters')),
            mathv('jpeace'+name,'sst_end_'+r,('+','sst_jtotal')),
            mathv('jtotal','sst_'+cost,('*','sst_quarters')),
            mathv('jsteady'+name,'sst_jpeace'+name,('-','sst_jtotal')),
            mathv('jearly'+name,'sst_jpeace'+name,('+','value:sst_stock_'+r),('/',2),('-','sst_jtotal')),
            Cond(check('jearly'+name,'<',0),inc('jexposed',1))])
    w.extend([mathv('jmissing','sst_end_alloys',('*',-1)),low('jmissing'),mathv('jfrontgap','sst_jearlya',('*',-1)),low('jfrontgap'),
              mathv('jfirstneed','sst_jfrontgap',('/','sst_jhalf'),('/','sst_py')),ceil('jfirstneed')])
    return w
_staffready11=False
exec(compile((home/'world11.py').read_text(encoding='utf8'),'world11.py','exec'))
_staffready11=True
exec(compile((home/'tech11.py').read_text(encoding='utf8'),'tech11.py','exec'))
exec(compile((home/'fleet11.py').read_text(encoding='utf8'),'fleet11.py','exec'))
